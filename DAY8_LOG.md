# Day 8 Log

Date: 2026-05-25

## Status

PROJECT.md §5 Day-8 acceptance is "at least 80% of 300 runs completed
against real backends." Real-backend credentials (`.env`) are not
configured in this environment. Day 8 splits cleanly into two halves:

- **Engineering deliverable (this session)**: production sweep tool —
  retry / resume / progress / failure breakdown — validated on a 150-run
  stub dry run.
- **Measurement deliverable (blocked)**: actual 300-run sweep against
  OpenAI + Mixtral. One CLI flag away once `.env` lands.

User was offered the choice on this and chose "推荐" (Option 1 above).
Documenting both halves below.

## Completed

### Sweep module (`src/eval/sweep.py`)

- `run_sweep(tasks, archs, backends, *, llm_factory, tool_factory, …)` —
  builds on Day-5's `run_one` instead of duplicating it.
- **Resume**: `existing_complete_keys(store)` reads back already-completed
  `(task_id, arch, backend)` tuples; sweep skips them. Failed rows
  (`completed=False`) stay in the store as forensics but don't block
  re-attempts.
- **Retry**: `is_retryable_error(error)` matches rate-limit / 429 /
  timeout / connection / 502 / 503 substrings. Up to `max_retries`
  attempts, exponential backoff (`backoff_base ** attempt`). Hard
  errors (auth, bad request, code bugs) fail immediately — no point
  burning budget on a permanently-broken call. `sleep_fn` is injectable
  so tests don't actually sleep.
- **Progress callback**: emits one of `pass | fail | error | skip` per
  combination. Lets the CLI render `[42/300] ✓ CD006 react openai` live
  without coupling the runner to formatting.
- `SweepResult` dataclass with `attempted` / `completed` / `passed` /
  `completion_rate()` / `pass_rate()` properties plus an
  `errors_by_kind` counter.
- `summarize(result, runs_all=…)` renders a fixed-width breakdown by
  arch + backend + error kind.

### Sweep CLI (`scripts/run_sweep.py`)

- `--backends openai mixtral` (default `stub`), `--architectures …`
  (default all three), `--judge {none,stub,openai,mixtral}`.
- `--limit N` for smoke runs, `--no-resume` for forced re-runs,
  `--no-score` to skip scoring entirely.
- Live progress; final summary; non-zero exit if completion <80%.
- Sandboxes `file_io_tool` to a fresh `tempfile.mkdtemp(...)` per run
  (so concurrent sweeps from different shells don't stomp each other).

### Tests (`tests/test_sweep.py`, 8 cases)

| Test | Covers |
|---|---|
| `test_is_retryable_error_keywords`           | substring match table |
| `test_run_sweep_runs_full_matrix`            | 2×2×2 = 8 combos all execute |
| `test_run_sweep_resume_skips_completed`      | re-run = 0 attempted, `resume=False` = re-runs all |
| `test_run_sweep_retries_then_succeeds`       | 2 RateLimit + 1 ok with `max_retries=3`, asserts 2 backoff sleeps |
| `test_run_sweep_hard_error_not_retried`      | `ValueError` fails immediately, 0 backoff |
| `test_run_sweep_progress_callback_fires`     | pass + fail callback statuses on a 2-task contains scorer |
| `test_existing_complete_keys_filters_to_completed` | failed rows don't block re-attempts |
| `test_summarize_renders_breakdown`           | per-arch + per-backend tables present |

## Design decisions

- **Resume on the (task, arch, backend) key, not run id.** A second
  sweep over the same store should be a no-op when nothing new exists.
  Skipping by completed-keys means partial-credit failures (e.g. one
  arch finished, one didn't) re-attempt only the broken cells, not
  the whole row.
- **Failed retries each get their own row.** Considered overwriting in
  place, rejected: the rows are cheap, the audit trail is valuable
  (Day 9 can plot "how many runs needed how many attempts" for free).
  Cost is some duplicate-key noise — query with `MAX(started_at) GROUP
  BY task_id, architecture, backend` if you want the latest only.
- **Retry detection by error-string substrings, not exception types.**
  We don't import `openai` directly — langchain-openai wraps it and the
  exception types are unstable across SDK versions. The substring set
  is the same patterns every production retry library matches; trade
  slight false-positives ("the user typed 'rate limit' in their
  question") for SDK independence.
- **`sleep_fn` is injectable.** Tests pass `sleeps.append` to capture
  backoff calls without real sleeping. Same trick the eval runner used
  on Day 5 for `llm_factory` / `tool_factory`; consistent project-wide
  convention.
- **Sweep CLI's threshold is 80%, not configurable.** That's the
  PROJECT.md §5 acceptance criterion baked in. If a future loosening
  is wanted, add `--threshold`; until then, the constant flags "this
  is what the spec said" at the call site rather than burying it in
  config.
- **Stub backend is part of the CLI surface, not just tests.** Lets
  any user verify the sweep tool works on a fresh clone before
  spending API tokens. Same rationale as the `--judge stub` flag from
  Day 7.

## Verification

```bash
.venv/bin/python -m pytest -q
```

Result: **88 passed in 1.81s** (80 prior + 8 new).

### Stub dry sweep (50 tasks × 3 archs × 1 stub backend = 150 runs)

```bash
rm -f data/sweep.sqlite
.venv/bin/python scripts/run_sweep.py --backends stub \
    --architectures single_llm react multi_agent \
    --db data/sweep.sqlite --judge stub
```

Summary:

```
total runs:     150
completed:      150/150 (100%)
scored pass:    6/150 (4%) of completed
skipped (resume): 0

by architecture:
  multi_agent     50/50  done     2 pass
  react           50/50  done     2 pass
  single_llm      50/50  done     2 pass

by backend:
  stub           150/150 done     6 pass

Wall time: 5.0s (0.03s/run avg)
Acceptance: completion 100% ≥ 80% ✓
```

Resume verified by re-running: `Wall time: 0.0s. Nothing to do (all
combinations already complete).`

The 6 passes are the two tasks where the stub answer (`"stub answer:
42"`) happens to match:

| Task ID | Scorer | Why it passes |
|---|---|---|
| CD006   | `contains` (ground_truth `"2"`) | `"2"` is a substring of `"42"` |
| TA008   | `judge` (stub judge always PASS)  | stub judge unconditionally returns PASS |

That's the correct behavior of the pipeline on stub data — wrong
*answers*, right *plumbing*. The acceptance threshold (80% completion)
is met trivially because stubs never raise; the *pass rate* number is
meaningless until real LLMs are in the loop.

## Still Not Verified

- **Real 300-run sweep.** The deliverable PROJECT.md §5 actually asks
  for. Blocked on `.env`. When credentials are configured:

  ```bash
  cp .env.example .env  # edit OPENAI_API_KEY, OPENAI_BASE_URL, MIXTRAL_*
  .venv/bin/python scripts/run_sweep.py \
      --backends openai mixtral \
      --architectures single_llm react multi_agent \
      --judge openai \
      --db data/sweep.sqlite
  ```

  Expected: ~10-12h wall clock (Mixtral dominates), ~$3-5 OpenAI cost
  via the proxy (estimate from PROJECT.md §5). The sweep can be
  interrupted and resumed; partial progress is durable in the SQLite
  store after every single run.

- **Backoff timing in production.** The retry math (`2 ** attempt`
  seconds) is fine for hand-wavy rate limits but hasn't been tuned
  against any real provider's actual 429-Retry-After response. If real
  sweeps show high retry rates, the right fix is to honor
  `Retry-After` headers from langchain-openai's exception payload.
  Adding that is a one-function change in `is_retryable_error` and a
  delay-extraction helper.

- **Tool-failure breakdown.** Stubs never call tools, so the
  per-architecture tool-failure column reads 0 across the board. Real
  sweeps will exercise this — `RunRecord.tool_failure_count` is
  already populated by the Day-5 trace collector.

## Compounding effects from prior days

- Day 5's `RunRecord.extra` (JSON column) absorbs the Day-7 scorer
  metadata without a schema bump.
- Day 6's `tasks.jsonl` validator means the sweep's first failure mode
  ("malformed task") can't even reach the runner.
- Day 7's `completed` vs `success` split is what lets this sweep's
  retry logic distinguish "this run is worth retrying" (no completion)
  from "this run failed the scorer" (re-running won't help).

Each day's design decision compounded: Day 8 added ~250 lines
(sweep.py 200 + CLI 130 + tests 200, minus reuse) on top of
infrastructure that was already correct.

## Next Step

Day 9: Streamlit dashboard — three views per PROJECT.md §3.6 (Run
Config, Live Trace, Cross-Run Comparison). Data source is the SQLite
store the sweep just populated. Until the real sweep runs, the
dashboard can be developed against the stub data (`data/sweep.sqlite`)
and will pick up real numbers automatically once they land.
