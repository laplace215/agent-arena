# Day 5 Log

Date: 2026-05-25

## Completed

### Trace data model (`src/trace/models.py`)

- `RunRecord`: per-(task, architecture, backend) row — latency, LLM/tool
  counts, token totals, cost, final answer, success, error, JSON `extra`.
- `StepRecord`: per-step row (`kind ∈ {"llm","tool"}`) — name, timing,
  tokens, cost, output preview (200-char cap), error string.

Pure dataclasses, no DB coupling. Step `run_id`/`idx` are stamped by
`RunRecorder.build_record` so callers don't need to bookkeep them.

### SQLite store (`src/trace/store.py`)

- `SQLiteStore(path)` — auto-creates schema, `PRAGMA foreign_keys = ON`,
  parent-dir auto-mkdir. Two tables `runs` / `steps` with composite PK
  `(run_id, idx)` and FK back to `runs(id)`.
- API: `insert_run(run, steps)`, `fetch_runs()`, `fetch_steps(run_id)`.
- Stuck with stdlib `sqlite3` — no SQLAlchemy. The schema is fixed and
  closed; an ORM adds dependency weight without buying anything.

### Trace logger (`src/trace/logger.py`)

`TraceCollector(BaseCallbackHandler)`:

- Hooks `on_chat_model_start` / `on_llm_start` / `on_llm_end` / `on_llm_error`
  and `on_tool_start` / `on_tool_end` / `on_tool_error`.
- Tracks pending events by langchain's `run_id` (UUID), so concurrent
  LLM/tool spans don't get mixed.
- Pulls tokens from `response.llm_output["token_usage"]` (ChatOpenAI
  convention); stays at zero when absent (stub LLM, providers that don't
  report usage).
- Cost = `(prompt_tokens × in_price + completion_tokens × out_price) / 1e6`.
- Detects `"ERROR: …"` tool outputs (the convention from `build_tools`
  Day-3 wrappers) and marks them as failures so `tool_failure_count`
  reflects real-world re-plan triggers, not just hard exceptions.

`RunRecorder`:

- Dataclass + context manager. `with recorder:` brackets the wall-clock
  timer; `recorder.callbacks` is what you pass into the agent runner.
- `build_record(final_answer=…, success=…, error=…)` returns
  `(RunRecord, list[StepRecord])` with run_id stamped on every step and
  totals (llm_count, tool_count, failures, tokens, cost) aggregated.

### Callbacks plumbed through the agents

All three runners gained `callbacks: list[BaseCallbackHandler] | None = None`:

- `run_single_llm` → passes config to the LLM `.invoke()` and to each
  inline `tool.invoke()`.
- `run_react` → passes config straight to `agent.invoke(...)`; langgraph
  fans it out to both LLM and tool nodes.
- `run_multi_agent` → passes config to planner / critic / finalizer
  invocations and recursively into `run_react` for the worker. The
  compiled graph also gets the config so LangGraph itself can propagate.

Behavior is unchanged when `callbacks=None` (the existing 41 tests still
pass without modification).

### Task loader (`src/eval/tasks.py`)

- `Task` dataclass with the fields PROJECT.md §3.4 specified
  (`expected_steps`, `required_tools`, `scoring`, `ground_truth`).
- `load_tasks(path)` for JSONL: skips blank lines and `#`-prefixed
  comments, raises with line-number context if a record is missing
  `id`/`question`.

### Eval runner (`src/eval/runner.py`)

- `run_one(task, architecture, backend, *, llm, tools, store=None, …)`
  - Owns the `RunRecorder`, dispatches by architecture, catches any
    runtime exception into `run.error` so a bad task can't abort a
    matrix sweep.
  - `success := non-empty final_answer AND no error`. Correctness scoring
    is Day 7.
- `run_matrix(tasks, architectures, backends, *, llm_factory, tool_factory,
  price_factory, store)`
  - Factories take the backend name. Production passes `build_llm`;
    tests pass a stub closure. Keeps the runner decoupled from the
    LLM/config layer.

### Demo set + script

- `tasks/demo.jsonl` — 5 small tasks (3 calc, 1 file_io, 1 factual)
  matching the expected-tools / scoring convention from PROJECT.md §3.4.
- `scripts/run_eval_demo.py` — `--backend stub|openai|mixtral`,
  `--architectures single_llm react multi_agent`, writes to
  `data/demo.sqlite`. Stub backend works without `.env`, so the whole
  pipeline is exercisable on a fresh clone.

## Design decisions

- **Callbacks, not LLM wrapping.** Considered subclassing `BaseChatModel`
  to intercept `.invoke`. Rejected: it doesn't see `create_react_agent`'s
  internal tool steps without re-wrapping each `BaseTool`. The callback
  handler interface already covers both — no model/tool subclassing
  required, no plumbing leak into `tool_binding.py`.
- **"ERROR:" string convention as the failure signal.** `build_tools`
  already swallows `ToolError` into `"ERROR: …"` text so the agent can
  re-plan; the collector reuses that string instead of inventing a
  parallel exception channel. One convention, two consumers.
- **Scoring deferred to Day 7.** `success` is structural only — did the
  agent return *something*. Wiring LLM-as-judge or rule-based scoring
  before Day 7 risks coupling decisions before Day 6's real task set
  exists.
- **Factories in `run_matrix`.** Lets tests inject a `StubChatModel`
  closure without monkeypatching `build_llm`. Also gives Day 8 a clean
  hook for batching / rate-limit handling per backend.
- **JSON-encoded `extra` column on `runs`.** Open escape hatch for
  per-architecture metadata (subtask count, retry count, etc.) without
  schema migration. Empty `{}` today; populated by Day 6/7 when scorers
  start emitting their own diagnostics.

## Verification

```bash
.venv/bin/python -m pytest -v
```

Result: **52 passed in 1.46s** (41 prior + 11 new).

| File | Tests |
|---|---|
| `test_trace_store.py` | 3 |
| `test_trace_logger.py` | 4 |
| `test_eval_runner.py` | 4 |

End-to-end demo:

```bash
.venv/bin/python scripts/run_eval_demo.py --backend stub \
    --architectures single_llm react --db data/demo.sqlite
```

Output: 10 run rows + 10 step rows persisted (5 tasks × 2 archs, stub
returns no tool calls so each run is one LLM step). Confirmed by reading
the SQLite file back: `SELECT COUNT(*) FROM runs/steps` = 10/10, sample
row has the expected shape.

## Still Not Verified

- Real LLM token/cost numbers. The collector reads
  `response.llm_output["token_usage"]`, but neither backend has been
  exercised live yet. Once `.env` is set, run
  `scripts/run_eval_demo.py --backend openai --architectures single_llm`
  and confirm `total_input_tokens > 0` and `total_cost_usd > 0`.
- Multi-agent path under the demo. The stub LLM only emits one canned
  reply, which makes the planner's subtask list trivially short. Worth
  a real-LLM rerun once tokens are flowing.
- Concurrency. Recorder is fine for sequential runs only; if Day 8's
  matrix sweep parallelizes, we'll need a separate `TraceCollector`
  per future/thread (each `RunRecorder` already owns its own, so the
  shape is right).

## langchain.agents migration — still deferred

Same situation as Day 3 / Day 4: warning, not error; `langgraph==1.2.1`
still ships the legacy `create_react_agent`. Day 6 (task-set authoring)
doesn't touch the agent layer, so the natural window to migrate is when
Day 8 surfaces an actual rate-limit or batching need that motivates
pulling the `langchain` umbrella.

## Next Step

Day 6: assemble the 50-task set (HotpotQA-derived + hand-authored) into
`tasks/tasks.jsonl`, following the same schema the demo set already uses.
