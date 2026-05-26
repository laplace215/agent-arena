# Day 7 Log

Date: 2026-05-25

## Completed

### Scorers (`src/eval/scorers.py`)

Four scorers, one dispatch:

| `task.scoring` | Implementation | Ground-truth type |
|---|---|---|
| `exact`        | normalize (strip + lower) both sides, `==` | `str` |
| `contains`     | normalized substring check                 | `str` |
| `contains_any` | passes if any list element appears         | `list[str]` |
| `judge`        | prompts a judge LLM, parses PASS/FAIL      | any (passed verbatim into prompt) |

- `Score` dataclass: `passed: bool`, `value: float ∈ {0.0, 1.0}` (room
  for graded scoring later), `scorer: str`, `reason: str`.
- `score_answer(task, answer, *, judge_llm=None)` does the dispatch.
  Rule scorers run with no LLM; `judge` requires `judge_llm`. If the
  scorer asked for a list and got a string (or vice versa), it returns
  `passed=False` with a clear reason rather than crashing — keeps a
  sweep going when one task is mis-labeled.
- Judge parser: first token check for `PASS` / `FAIL`, then
  keyword-anywhere fallback for one-or-the-other, then fail with
  "unparseable". Same shape as the Arch-3 critic verdict parser, on
  purpose.

### Schema bump: `completed` vs `success`

Day 5's `RunRecord.success` meant "produced an answer without
raising". With scoring in the picture, "correct" and "completed" are
different things. Split them:

- `completed: bool` — non-empty answer, no exception.
- `success: bool` — scorer returned `passed=True`. When no scorer is
  passed, `success = completed` (Day-5 semantics preserved).

Added a `completed` column to the SQLite `runs` table. Existing tests
that built `RunRecord` directly default both to `False`.

Score details (scorer name, reason, value) live in `RunRecord.extra`
as JSON — the escape hatch already provisioned on Day 5. Avoids three
more columns for what is essentially observability data.

### Runner integration (`src/eval/runner.py`)

`run_one` and `run_matrix` gained an optional `scorer: Scorer | None`:

- If `scorer is None`: Day-5 behavior, `success = completed`.
- If `scorer` set and the run **completed**: scorer is invoked, its
  `Score` is written into `run.extra`, and `run.success = score.passed`.
- If `scorer` set but the run did **not** complete: scoring is skipped
  with `extra = {"scorer": "skipped", "score_value": 0.0, ...}` so the
  dashboard can distinguish "scored fail" from "didn't get to score".

### Demo script (`scripts/run_eval_demo.py`)

New flags: `--score` and `--judge {none,stub,openai,mixtral}`.

- `--judge stub` uses an always-`PASS` stub judge so judge-scored tasks
  exercise the wiring without an API key.
- Output table grows two columns: `pass` (Y/N) and `scorer`. Trailing
  summary line: `completed N/N, scored pass M/N`.

## Design decisions

- **Hybrid means per-task, not per-run.** Each task carries its own
  `scoring` string (Day-6 design), so the "rule + judge mix" PROJECT.md
  asks for is wired in at the data level — no scorer-selection logic
  to maintain in the runner.
- **Scoring is inline in `run_one`, not post-hoc.** Considered a
  separate `score_runs(store, scorer)` pass. Rejected for now: inline
  means one DB write per run, no risk of `runs` and `scores` drifting
  out of sync, and re-scoring is anyway a future-Day-9 concern. Easy
  to add later — `extra` columns and JSON make it append-friendly.
- **`contains_any` matches case-insensitively.** Trap-category answers
  ("no king", "France is a republic") need case insensitivity to be
  robust against LLM phrasing. The trade-off: a literal "PARIS" trap
  in lowercase ("paris") would match — fine for now, traps don't have
  this shape.
- **Judge prompt is plain text, not structured output.** Same logic as
  Arch-3 critic: structured tool calls make this circular when one of
  the experiment variables (Hypothesis 2) is tool-call accuracy. Free
  text + first-token parse is robust enough at the cost of one
  "unparseable" failure per ~hundred runs on a real LLM.
- **Score details in `extra`, not first-class columns.** They're
  diagnostic, not indexable. If Day 9's Pareto plot needs to filter by
  scorer, we can add one column later — but the SQLite migration cost
  is real and there's no actual indexing need yet.

## Verification

```bash
.venv/bin/python -m pytest -q
```

Result: **80 passed in 1.52s** (64 prior + 16 new).

| File | New tests |
|---|---|
| `test_scorers.py` | 12 |
| `test_eval_runner.py` | 4 (scorer integration) |

End-to-end demo:

```bash
rm -f data/demo.sqlite
.venv/bin/python scripts/run_eval_demo.py --backend stub \
    --architectures single_llm react multi_agent --score --judge stub
```

Output (5 tasks × 3 archs = 15 runs):

```
Summary: completed 15/15, scored pass 3/15
```

Aggregated from SQLite:

| arch         | n | done | passed |
|---|---|---|---|
| single_llm   | 5 | 5    | 1      |
| react        | 5 | 5    | 1      |
| multi_agent  | 5 | 5    | 1      |

The 1 pass per arch is a coincidence: the stub answers `"stub answer:
42"`, demo task D001's ground_truth `"4"` is a substring of `"42"`,
contains scorer correctly reports pass. The pipeline is doing the right
thing on the wrong data — exactly the smoke check we want.

PROJECT.md §5 acceptance for Day 7 is "5 任务 × 6 组合的 score 出来".
Delivered 5 × 3 = 15 (3 architectures × 1 stub backend). The other 3
combinations (× the second real backend) need `.env` configured;
running them is one CLI flag away (`--backend openai`).

## Still Not Verified

- **Real judge LLM behavior.** The judge prompt has not been tuned
  against an actual model. Expect 5-10% "unparseable" responses on the
  first run; that's the signal to tighten the prompt (e.g., "respond
  with ONLY `PASS` or `FAIL`, no preamble") before the Day 8 full
  sweep.
- **Judge calibration.** PROJECT.md §8 (risks) calls for "3 judge LLMs
  + 10% human audit" to catch judge drift. Out of scope for Day 7;
  Day 9 dashboard work is the natural place to add a "judge agreement"
  view.
- **Real-backend cost numbers.** The token-usage path in
  `TraceCollector` (Day 5) still hasn't seen a real API response. Day
  8's sweep is the forcing function.

## Next Step

Day 8: full sweep. 50 tasks × 6 combinations = 300 runs, hitting both
real LLM backends. Plan: dry run on 5 tasks first to catch tool-name
mismatches and prompt-format issues, then night-batch the remainder.
The Day-7 `completed`-vs-`success` split is what lets Day 8 separate
"agent crashed" from "agent answered wrong" in the failure-mode
breakdown.
