# Task Set

50 benchmark tasks distributed across five categories (PROJECT.md §3.4).

| Category | Count | ID prefix | Origin |
|---|---|---|---|
| `information_retrieval` | 12 | `IR` | HotpotQA validation (single-fact framing) |
| `multi_hop`             | 10 | `MH` | HotpotQA validation (multi-hop framing) |
| `code_data`             | 10 | `CD` | hand-authored — calculator / code_exec / file_io |
| `tool_combination`      |  8 | `TC` | hand-authored — requires ≥3 tool invocations |
| `trap_ambiguity`        | 10 | `TA` | hand-authored — unanswerable / ambiguous / contradictory |

## Files

- `tasks.jsonl` — the canonical 50-task set. **Committed.** Regenerate
  with `scripts/build_tasks.py`.
- `_hotpotqa_subset.jsonl` — 30 filtered HotpotQA validation samples
  (short answers, no yes/no, de-duplicated). **Committed**, so the build
  is reproducible without re-fetching. Refresh with
  `scripts/fetch_hotpotqa.py`.
- `demo.jsonl` — 5-task smoke set used by `scripts/run_eval_demo.py`.

## Schema (one JSON object per line)

```json
{
  "id": "IR001",
  "category": "information_retrieval",
  "question": "What government position was held by …",
  "ground_truth": "Chief of Protocol",
  "expected_steps": "2-4",
  "required_tools": ["web_search_tool"],
  "scoring": "contains"
}
```

| Field | Type | Notes |
|---|---|---|
| `id` | string | Unique. Prefix encodes category (`IR` / `MH` / `CD` / `TC` / `TA`). |
| `category` | string | One of the five PROJECT.md §3.4 categories. |
| `question` | string | The natural-language task given to the agent. |
| `ground_truth` | string \| list[string] | Reference answer(s). List used with `scoring="contains_any"`. |
| `expected_steps` | string | One of `"1"`, `"2-4"`, `"5+"`. Used to slice findings by complexity. |
| `required_tools` | list[string] | Tool names the task is intended to exercise. Documentation; agents are not forced to use them. |
| `scoring` | string | One of `exact` / `contains` / `contains_any` / `judge`. Scorers land in Day 7. |

Validation lives in [`src/eval/validate.py`](../src/eval/validate.py) and
runs via `scripts/validate_tasks.py` or `pytest tests/test_tasks_jsonl.py`.

## Reproducing

```bash
.venv/bin/python scripts/fetch_hotpotqa.py    # refresh _hotpotqa_subset.jsonl
.venv/bin/python scripts/build_tasks.py       # rebuild tasks.jsonl
.venv/bin/python scripts/validate_tasks.py    # check schema + distribution
```
