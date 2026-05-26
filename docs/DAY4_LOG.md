# Day 4 Log

Date: 2026-05-25

## Completed

### Arch-3: Multi-Agent (`src/agents/multi_agent.py`)

LangGraph `StateGraph` wiring three roles that all share the same `llm`:

```
START → planner → worker → critic ─┬─ worker  (next subtask, or retry same one)
                                    └─ finalizer → END
```

- **Planner**: one LLM call. Parses the response into 1-5 ordered subtasks
  via `parse_subtasks`. If parsing yields nothing, the original task becomes
  the single subtask.
- **Worker**: delegates to `run_react` (Arch-2). One full ReAct loop per
  subtask. On retry, overwrites the previous slot in `subtask_results`
  instead of appending.
- **Critic**: one LLM call. `parse_verdict` extracts `ACCEPT | RETRY | ABORT`
  from a free-form first line. ACCEPT advances `current_idx`. RETRY bumps
  `retries_for_current` (capped by `max_retries_per_subtask`, default 2);
  once the cap is hit a further RETRY is treated as ACCEPT so the run
  advances instead of looping forever. ABORT short-circuits to the finalizer.
- **Finalizer**: one LLM call. Concatenates the subtask/answer pairs into a
  single prompt and returns the model's reply as `final_answer`.

Public surface:

```python
@dataclass
class MultiAgentResult:
    final_answer: str
    subtasks: list[str]
    subtask_results: list[str]
    critic_verdicts: list[str]
    retry_count: int
    aborted: bool

def run_multi_agent(task, *, llm, tools,
                    max_retries_per_subtask=2,
                    worker_max_steps=10) -> MultiAgentResult: ...
```

### Design decisions

- **Worker reuses `run_react`** rather than re-implementing a tool loop.
  Keeps Arch-2 and Arch-3 honestly comparable: the *structure* (Planner +
  Critic wrapping a ReAct worker) is the only delta.
- **Retry budget caps in the critic, not the worker.** The worker is
  stateless; budget bookkeeping lives in the graph state where the routing
  function can see it. Out-of-budget RETRY silently advances — a deliberate
  choice so the run terminates rather than escalating to ABORT, which would
  truncate the rest of the plan.
- **Plain-text planner/critic outputs**, not structured tool calls. Two
  reasons: (1) the stub LLM used in tests doesn't need to know any tool
  schemas, and (2) Mixtral's tool-calling reliability is the very thing
  Hypothesis 2 measures — keeping the architecture itself off the tool-call
  path avoids confounding that measurement.
- **`recursion_limit=100`** on the compiled graph. Worst case with default
  budgets: 5 subtasks × (1 worker + 1 critic) × (1 + 2 retries) + planner +
  finalizer = 32 node visits. 100 leaves headroom without inviting runaways.
- **Same `llm` for all three roles.** PROJECT.md §3.1 is explicit that the
  architecture is the variable being studied, not model heterogeneity within
  a run.

### `langchain.agents.create_agent` migration — still deferred

Day 3 flagged the `LangGraphDeprecatedSinceV10` warning from
`create_react_agent`. Day 4 did not migrate. Reasons:

- The umbrella `langchain` package is not in `requirements.txt`; adding it
  pulls a much larger dependency tree just to silence a warning.
- The deprecated API still works in installed `langgraph==1.2.1` (V2.0
  removal, not V1.x).
- A migration touches both `react.py` and the worker step here. Better done
  as one focused change with its own tests, not bolted onto Day 4.

Plan: re-evaluate during Day 5 when the eval runner lands; if the runner
needs anything else from the `langchain` umbrella, do the migration in the
same pass.

## Verification

```bash
.venv/bin/python -m pytest -v
```

Result: **41 passed in 1.31s** (35 prior + 6 new).

New tests in `tests/test_multi_agent.py`:

| Test | Covers |
|---|---|
| `test_parse_subtasks_handles_numbered_and_bare_lines` | `1.`, `2)`, `3:`, bare-line fallback |
| `test_parse_verdict_extracts_keyword` | first-word match, keyword-anywhere fallback, empty default |
| `test_multi_agent_single_subtask_accepted_first_try` | minimal happy path; 4 LLM calls |
| `test_multi_agent_retry_then_accept` | retry replaces (not appends) the result slot |
| `test_multi_agent_abort_short_circuits_to_finalizer` | ABORT skips the unreached planned step |
| `test_multi_agent_retry_budget_exhausted_advances` | 3 RETRYs with budget=2 advance instead of looping |

Smoke covered: graph reaches finalizer in every branch, retry counter is
correct, `subtask_results` length matches accepted subtask count.

## Still Not Verified

- Live LLM behavior — only the stub is exercised. The first real run will
  need the planner/critic prompts checked against actual model outputs;
  the keyword-anywhere fallback in `parse_verdict` will probably mask
  ambiguous verdicts and need to be tightened.
- Worker actually calling tools inside the multi-agent loop — the stub
  ReAct paths in tests deliberately use no tool calls to keep the response
  sequence simple. Will get exercised by the Day 5 eval runner.
- Multi-subtask happy path with ≥2 ACCEPTs — covered structurally by the
  abort/retry tests but not as a dedicated case. Add if Day 5 turns up a
  state-leak bug.

## Next Step

Day 5: eval runner + trace logger + SQLite landing. Pulls all three
architectures together over a small fixture task set and writes per-step
cost / latency / tool / error records.
