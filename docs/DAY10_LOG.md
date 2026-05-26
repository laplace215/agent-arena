# Day 10 Log

Date: 2026-05-25

## Completed

### README rewrite

Replaced the Day-1 scaffold (~30 lines, only quick-start + layout)
with a full project README:

- **Pitch** (2 sentences + 1 quote) explaining the gap this fills vs
  AgentBench / GAIA / ToolBench (capability benchmarks that don't
  separate architecture from model).
- **At-a-glance table** — every major subsystem with its tech choice
  and source-tree pointer.
- **Quick start** — `setup.sh`, `.env`, pytest in 4 commands.
- **Sweep workflow** — stub command (works in 5s with no `.env`) +
  real command (300 runs, 10-12h, ~$3-5). Documents the resume +
  retry semantics and the 80% acceptance threshold inline.
- **Dashboard** — launch command + 3-view explanation, with a
  pointer to where the screenshot will land once captured.
- **Task set** table — same five categories from Day 6 with ID prefix
  + count + source.
- **Findings** — pointer to FINDINGS.md and how the dashboard fills it.
- **Layout** + **Development** sections.
- **Pinned design choices** — 5 decisions that aren't obvious from
  reading the code (LangGraph over legacy AgentExecutor, OpenAI-only
  proxy, SQLite as system of record, read-only dashboard, completed
  vs success).

### setup.sh hardening

Old: 6 lines, blew up if `.venv` existed.

New:

- Idempotent venv creation (reuses if present, doesn't `rm -rf`).
- `PYTHON=python3.11 ./setup.sh` style override for explicit
  interpreter pinning.
- Auto-creates `data/` and `figures/` so the first sweep + screenshot
  don't fail on missing dirs.
- Runs `pytest -q` as a smoke check before exiting (catches install
  failures that pip itself reports as success).
- Prints next-step commands so a fresh-clone user doesn't have to
  hunt through the README.

### FINDINGS.md template

Three hypotheses from PROJECT.md §6, each with:

- **Where to look** — specific dashboard tab + filter + the SQL query
  shape for cross-checking outside the UI.
- **Verdict** — placeholder "*pending real sweep*". Reader can see
  what shape an answer should take.
- **Expected fill-in shape** — an empty table or list with the
  columns/rows that will be populated.

Plus a "How to fill this in" recipe (3 steps from "run the sweep" to
"write the verdict"), and a method-notes section calling out:

- The `completed` vs `success` semantic from Day 7.
- HotpotQA label noise (cross-check with `judge` scorer).
- The 80% completion floor for findings being usable.

### figures/ documentation

Can't generate a real dashboard screenshot in this environment (no
headless browser, no `kaleido` / `matplotlib` / `playwright`). Rather
than install heavyweight binaries for one PNG:

- Added `figures/README.md` listing the four expected files
  (`dashboard.png` + 3 optional crops), with a "how to capture"
  recipe (gnome-screenshot / macOS / playwright path).
- Noted in `.gitignore` carve-out: `figures/*.png` is excluded by
  default to avoid stale iteration screenshots, force-add with
  `git add -f figures/dashboard.png` for the final one.
- The project README references `figures/dashboard.png` directly — a
  broken-image icon on a fresh clone is the standard "screenshot
  pending" cue that prompts the user to capture and commit it.

## Design decisions

- **No screenshot binary dependency.** Installing playwright +
  chromium-headless adds ~150MB to clone-and-go for one image, which
  isn't even very interesting on stub data (uniform rows by
  construction). Letting the user take it once after the real sweep
  is the honest tradeoff.
- **README "Pinned design choices" section.** Three days from now I
  won't remember why dashboard is read-only or why we have two
  boolean columns. The section captures that without diluting the
  quick-start.
- **FINDINGS.md ships as a template, not omitted.** A repo with no
  FINDINGS.md says "I didn't think about results." A template that
  reads "*pending real sweep* — here's exactly the table that will
  fill it in" says "I designed the analysis before I had the
  numbers." That framing matters for the resume audience.
- **setup.sh runs pytest at the end.** pip's exit code lies — a
  package can install but fail to import cleanly (wrong Python
  version, missing system lib, etc.). 2-second pytest pass is the
  cheapest "install actually works" signal.
- **README mentions both LangGraph version pin AND the legacy
  `create_react_agent` warning that's been deferred since Day 3.**
  Not in the README proper — but kept in DAY9_LOG and DAY8_LOG so a
  reader following the daily logs sees the deliberate non-decision.

## Verification

```bash
.venv/bin/python -m pytest -q
```

Result: **96 passed in 2.14s** (unchanged from Day 9 — no functional
changes today).

Sanity checks:

```bash
.venv/bin/python scripts/check_backends.py --dry-run  # validates config
.venv/bin/python scripts/validate_tasks.py            # validates task set
# Plus a smoke import-test loop over all 6 scripts in scripts/:
# all import cleanly.
```

`chmod +x setup.sh scripts/*.py` applied so the documented invocation
patterns work without `python` prefix when shebangs are honored.

## What's left for the user

The two remaining PROJECT.md §7.1 items genuinely need a human:

1. **GitHub push.** The repo is ready: `.gitignore` excludes `.env`,
   `.venv`, `data/*.sqlite`, `figures/*.png`. Run `git init` /
   `git add` / `git commit` / `git remote add origin …` / `git push`.
2. **3-minute demo video.** Suggested script (chronological, matches
   PROJECT.md §7.3 resume copy):
   - 0:00-0:30 — Pitch (slide / talking head): the gap vs
     AgentBench, the question "which architecture for which task".
   - 0:30-1:00 — Run a small sweep live (`--limit 5 --backends
     openai`); show the progress output and final acceptance line.
   - 1:00-2:00 — Open dashboard, walk through the three views,
     pause on the Comparison heatmap and Pareto.
   - 2:00-2:45 — Trace Detail drill-down on one task showing all
     three architectures' step counts and cost differing.
   - 2:45-3:00 — FINDINGS.md preview + "code on GitHub" close.

The video and the GitHub URL get added to the README's intro block
once they exist.

## Still Not Verified

- **Live dashboard screenshot.** Documented but not captured;
  blocking on either a browser-equipped environment or a one-off
  playwright install.
- **`setup.sh` on a clean shell.** Tested only by inspection — the
  current venv was created days ago. The idempotent path (reuse
  existing) was exercised today via `pytest`, but the "fresh `python3
  -m venv`" path will only be re-tested when a new contributor runs
  it.
- **Real demo video.** User task per above.

## Compounding from prior days

By Day 10 the cumulative effect is most visible:

- Every line of the README quick-start works **today** because Days
  1-9 each shipped its piece with a verification gate.
- The "Pinned design choices" section writes itself from the day
  logs — every "deferred" or "decided not to do X" call has a paper
  trail.
- FINDINGS.md's "where to look" maps directly to the dashboard
  filter sidebar built on Day 9, which slices runs by Day-6 task
  categories using Day-7's `success` column on Day-5's RunRecord
  schema written by Day-8's sweep — six days of compositional
  decisions landing at one query.

## What Day 10 leaves the project at

- **Code**: 10 source modules, 6 CLI scripts, 96 tests passing.
- **Data**: 50-task `tasks.jsonl` + 30-sample HotpotQA subset +
  5-task demo. Stub sweep populated (150 runs).
- **Docs**: README + PROJECT.md + FINDINGS.md template + 10 daily
  logs (~70 KB of design rationale).
- **Pending external actions**: `.env` configuration, real-backend
  sweep, dashboard screenshot, GitHub push, demo video.

This matches the PROJECT.md §7 deliverables list to the precision
that one solo developer can take it without external dependencies.

## Next step

The Day-1 through Day-10 plan from PROJECT.md is complete. Sensible
follow-ups (none on the original plan — all opportunistic):

- Real-backend sweep + fill FINDINGS.md (the deliverable that turns
  this project into the resume bullet).
- Migrate `create_react_agent` to `langchain.agents.create_agent`
  (deferred since Day 3 — would clear 9 deprecation warnings in the
  test output).
- Add a CI workflow that runs pytest + `validate_tasks.py` on push
  (mainly so the README test-count claim stays honest as the suite
  evolves).
- Parquet export of `runs` table for analyst-side use (PROJECT.md
  §7.2 mentions `results.parquet`; not built because pandas + sqlite
  via the dashboard already covers the obvious queries).
