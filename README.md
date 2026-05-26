# Agent Arena

Benchmark and compare three agent architectures — **Single-LLM**,
**ReAct**, and **Multi-Agent (Planner/Worker/Critic)** — across two LLM
backends (OpenAI-compatible proxy + local Mixtral) on 50 multi-step
tasks. Live trace + cost + score for every run, dashboard for
cross-run comparison.

> Existing benchmarks (AgentBench, GAIA, ToolBench) measure absolute
> agent capability. They don't tell you which **architecture** is the
> right choice for which task class at which cost. Agent Arena
> answers that question.

See [PROJECT.md](PROJECT.md) for the full PRD; the design and trade-offs
behind each day's work live in [DAY1_LOG.md](DAY1_LOG.md) …
[DAY9_LOG.md](DAY9_LOG.md).

## At a glance

| Component | Tech | Location |
|---|---|---|
| Agent architectures | LangGraph + langchain-core | [`src/agents/`](src/agents/) |
| LLM backends | langchain-openai (OpenAI proxy + local Mixtral) | [`src/llm/`](src/llm/) |
| Tools (5) | sympy, sandboxed `subprocess`, file_io, DuckDuckGo, in-mem KG | [`src/tools/`](src/tools/) |
| Trace + storage | callback handler + SQLite | [`src/trace/`](src/trace/) |
| Eval runner + scorers + sweep | rule + LLM-as-judge | [`src/eval/`](src/eval/) |
| Dashboard | Streamlit + Plotly | [`src/dashboard/`](src/dashboard/) |
| Task set | 50 tasks, 5 categories (22 HotpotQA + 28 hand-authored) | [`tasks/`](tasks/) |

## Quick start

```bash
./setup.sh                           # python3 -m venv .venv + pip install
cp .env.example .env                 # fill in OPENAI_API_KEY / OPENAI_BASE_URL
source .venv/bin/activate

python scripts/check_backends.py     # validate backend config (no API call)
python -m pytest -q                  # 96 tests, ~2s
```

## Running a sweep

The full sweep is 50 tasks × 3 architectures × 2 backends = 300 runs.
~10-12h wall clock (Mixtral dominates), ~$3-5 OpenAI cost via the proxy.

```bash
# Stub dry run — no .env needed, validates the pipeline in ~5s
python scripts/run_sweep.py --backends stub \
    --architectures single_llm react multi_agent \
    --db data/sweep.sqlite --judge stub

# Real sweep, both backends
python scripts/run_sweep.py \
    --backends openai mixtral \
    --architectures single_llm react multi_agent \
    --judge openai \
    --db data/sweep.sqlite
```

Resumable: interrupt with `Ctrl-C`, re-run — only the missing
combinations get attempted. Failed retries leave a forensic row but
don't block re-attempts. Threshold for non-zero exit is 80% completion
(PROJECT.md §5).

`--limit N` for smoke runs. `--no-resume` to force a re-sweep.
`--judge {none,stub,openai,mixtral}` picks the judge LLM (used only by
tasks with `scoring="judge"`).

## Dashboard

```bash
streamlit run src/dashboard/app.py
```

Three views over the same SQLite store the sweep wrote to:

1. **Run Browser** — filterable table of all runs (architecture /
   backend / category / status).
2. **Trace Detail** — pick a run, see its step-by-step LLM + tool
   timeline, scorer reason, final answer.
3. **Cross-Run Comparison** — the headline view:
   - Heatmap of pass rate by `architecture × category`
   - Pareto scatter: cost vs pass rate, color = architecture
   - Failure-mode stacked bar per architecture

![dashboard](figures/dashboard.png)

To regenerate the screenshot:

```bash
streamlit run src/dashboard/app.py --server.port 8765 --server.headless true
# in another shell, screenshot http://localhost:8765 (any headless browser tool)
```

## Task set

50 tasks across 5 categories, validated by `scripts/validate_tasks.py`:

| Category | Count | ID prefix | Source |
|---|---|---|---|
| `information_retrieval` | 12 | `IR` | HotpotQA validation (short-answer, bridge type) |
| `multi_hop` | 10 | `MH` | HotpotQA validation (multi-hop framing) |
| `code_data` | 10 | `CD` | hand-authored — math / parsing / file I/O |
| `tool_combination` | 8 | `TC` | hand-authored — must invoke ≥3 tools |
| `trap_ambiguity` | 10 | `TA` | hand-authored — unanswerable / contradictory |

Each task carries `expected_steps`, `required_tools`, and a `scoring`
choice (`exact` / `contains` / `contains_any` / `judge`). Rebuild via
`scripts/build_tasks.py`; the HotpotQA subset is committed for
reproducibility.

## Findings

[FINDINGS.md](FINDINGS.md) tracks the three hypotheses from PROJECT.md
§6 (multi-agent overhead, Mixtral tool-call reliability, ReAct +
GPT-4o-mini Pareto). It's a template until the real sweep runs — once
`data/sweep.sqlite` has real numbers, the dashboard's Comparison tab
fills it in.

## Layout

```
src/agents/      Single-LLM / ReAct / Multi-Agent
src/llm/         Backend config + factory
src/tools/       calculator, file_io, code_exec, web_search, kg_retrieve
src/trace/       RunRecord + StepRecord, SQLite store, callback logger
src/eval/        Runner, scorers, sweep, task loader, validator
src/dashboard/   Streamlit views + data layer
scripts/         CLIs: check_backends, build_tasks, validate_tasks,
                 fetch_hotpotqa, run_eval_demo, run_sweep
tasks/           tasks.jsonl + HotpotQA subset + 5-task demo set
tests/           96 unit + integration tests
data/            SQLite stores (gitignored)
figures/         README screenshots
```

## Development

```bash
python -m pytest -q                   # 96 tests, ~2s, no network
python -m pytest -v                   # verbose
python scripts/validate_tasks.py      # check tasks.jsonl schema + distribution
```

Tests use a `StubChatModel` (see `tests/_stub_llm.py`) — no API calls,
no network. The real-backend smoke check is `scripts/check_backends.py`.

## Pinned design choices

- **LangGraph for multi-agent, not raw LangChain agents.** Day-3 chose
  the modern API; legacy `AgentExecutor` is end-of-life.
- **OpenAI-compatible only on the proxy side.** PROJECT.md §10
  documents why Anthropic API is skipped (no console key); Day-1
  config slot is reserved for it.
- **SQLite, not Parquet, as the system of record.** Sweep writes one
  row per run + step. Parquet export is a future analyst-side
  convenience, not a primary store.
- **Dashboard is read-only.** Long-running sweeps don't belong inside
  a Streamlit thread; the CLI is the trigger surface.
- **`completed` vs `success` are separate columns.** "Crashed" and
  "wrong answer" are different signals — the failure-mode breakdown
  depends on the distinction.

## License

(unspecified — add before pushing)
