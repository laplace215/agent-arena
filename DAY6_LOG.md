# Day 6 Log

Date: 2026-05-25

## Completed

### HotpotQA fetcher (`scripts/fetch_hotpotqa.py`)

- Pulls validation samples from the HuggingFace datasets-server
  (`hotpotqa/hotpot_qa` config `distractor`). Stdlib `urllib` only, no
  `datasets` package, no auth.
- Filters: non-empty answer, ≤ 4 whitespace tokens, drops yes/no
  (too easy to game with a coin-flip), de-dupes by question.
- Output: `tasks/_hotpotqa_subset.jsonl`. **Committed** so the build
  doesn't depend on re-fetching.

Fetched 30 samples (all `level=hard`, 26 bridge / 4 comparison, mean
answer length 2.3 tokens).

### Task assembler (`scripts/build_tasks.py`)

- HotpotQA subset → first 12 become `information_retrieval` (IR001-IR012),
  next 10 become `multi_hop` (MH001-MH010). Same data, different framing
  via `required_tools` and `expected_steps`.
- 28 hand-authored tasks defined literally in the script:
  - 10 `code_data` (CD001-CD010): sum/primes/Fibonacci/sort/mean/stddev/
    string-reverse/vowel-count/file-io round-trip/Collatz.
  - 8 `tool_combination` (TC001-TC008): each genuinely needs ≥3 tool
    invocations across calculator / code_exec / file_io.
  - 10 `trap_ambiguity` (TA001-TA010): unanswerable, contradictory, or
    contains a false presupposition. Designed to make the Critic in
    Arch-3 earn its keep.
- Output: `tasks/tasks.jsonl`, 50 lines. **Committed.** Re-run is
  idempotent.

### Validator (`src/eval/validate.py` + CLI + test)

- `validate_tasks(list[Task])` returns a list of human-readable errors.
- Checks: unique IDs, non-empty question, known scoring + tool names,
  ground_truth type matches scorer (`contains_any` → list,
  `contains`/`exact` → string), category distribution matches PROJECT.md
  §3.4 exactly, no extra categories.
- `scripts/validate_tasks.py` exits non-zero on failure (CI-friendly).
- `tests/test_tasks_jsonl.py` runs the validator on the committed file
  + 5 negative cases that prove each check actually fires.

### Schema additions

The `Task` dataclass already had all the fields PROJECT.md §3.4 wanted
(carried over from Day 5). New today: a small vocabulary frozen in
`validate.py`:

- `KNOWN_TOOLS` — 5 names matching `build_tools` output (Day 3).
- `KNOWN_SCORERS` — `exact` / `contains` / `contains_any` / `judge`.
  These four are what Day 7 will implement; nothing else should appear
  in the JSONL.
- `EXPECTED_CATEGORY_COUNTS` — the (12, 10, 10, 8, 10) split from §3.4.

## Design decisions

- **HotpotQA fills both IR and MH categories.** The questions are
  bridge-type multi-hop by construction, so the same source supports
  "looks like a single lookup" (IR framing) and "needs chained lookups"
  (MH framing). Cheaper than authoring two separate sets, and lets the
  experiment compare what `expected_steps` actually predicts.
- **Comparison-type HotpotQA kept in IR, not MH.** Comparison questions
  ("Who is older, X or Y?") have a fixed two-Wiki-page pattern that
  doesn't really exercise multi-hop chaining — they're closer to
  parallel-lookup-and-compare. Letting them sit in IR keeps MH
  distinctly "chained".
- **`required_tools` is documentation, not policy.** The runner doesn't
  enforce which tools an agent uses. Tells the analyst "this is what we
  expected to see," so Day 9 dashboards can compare expected vs actual
  tool selection per architecture.
- **`scoring` is declared per-task but unused today.** Day 7 implements
  the scorers. Pinning the choice now means task authors think about
  *how* an answer would be judged at the moment they write it — better
  than retro-fitting scorers to existing tasks.
- **`contains_any` for traps.** Trap answers have many phrasings ("no
  king," "France is a republic," "no monarch") — any of them count. For
  the "Mount Everest vs Sun" trap (TA008), no short substring captures
  the right reasoning, so it's the one `judge`-scored task.
- **Build artifact is committed, not generated at test time.** Treating
  `tasks.jsonl` as data (not as a test fixture) means CI doesn't need
  network and the file is reviewable in PR diffs. Re-fetching HotpotQA
  is a deliberate refresh action, not a per-CI side effect.
- **All HotpotQA samples are `level=hard`.** The filter doesn't ask for
  it; it just falls out of the validation set's distribution. Means
  every benchmark task is at least as hard as a hard HotpotQA question
  — good for separating architectures, possibly too uniform once we
  want to slice by difficulty. Day 8 can add a `level` field if needed.

## Verification

```bash
.venv/bin/python scripts/fetch_hotpotqa.py
.venv/bin/python scripts/build_tasks.py
.venv/bin/python scripts/validate_tasks.py
.venv/bin/python -m pytest -q
```

Result: **64 passed** (52 prior + 12 new), validator output `OK`.

New tests in `tests/test_tasks_jsonl.py` (12 total):

| Test | Covers |
|---|---|
| `test_tasks_jsonl_exists_and_validates` | the file passes the validator |
| `test_tasks_jsonl_has_50_tasks` | count is 50 |
| `test_tasks_jsonl_ids_are_unique_and_prefixed` | ID prefix matches category |
| `test_validator_flags_unknown_tool` | negative case |
| `test_validator_flags_wrong_ground_truth_type` | negative case |
| `test_validator_flags_missing_category` | negative case |
| `test_validator_flags_duplicate_id` | negative case |
| `test_category_count_in_jsonl[…]` | parametrized × 5 categories |

## Still Not Verified

- **Real-LLM solvability.** Whether the hand-authored tool-combination
  and trap tasks actually produce useful behavioral differences across
  the three architectures is unknown until Day 8's full sweep runs. If
  some are too easy or too hard, the plan in PROJECT.md §5 already
  budgets task replacement on Day 6 — but that required Day-5 traces
  with real LLMs, which we don't have yet (no `.env`). Expect a
  per-task pass of "swap the boring ones" after the first real sweep.
- **HotpotQA answer fidelity.** Each HotpotQA answer is treated as
  ground truth with `scoring="contains"`. If the dataset has noisy
  labels (a known HotpotQA issue), some "failures" in the sweep won't
  be the agent's fault. Day 7's judge scorer is the planned
  countermeasure; nothing to do here.
- **Tool name coverage.** `web_search_tool` is required by all 22
  HotpotQA tasks but the host has no `web_search` API key plumbed yet
  (Day 2 used an injectable DuckDuckGo client; the real backend isn't
  wired). Will surface as ERROR-string tool failures during sweep,
  which the trace logger already accounts for.

## Next Step

Day 7: scorer implementations (`exact` / `contains` / `contains_any` /
`judge`) + integration into the eval runner so `RunRecord.success`
reflects actual correctness, not just "produced some answer".
