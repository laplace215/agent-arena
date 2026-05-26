from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from src.trace.models import RunRecord
from src.trace.store import SQLiteStore

from .runner import Architecture, run_one
from .scorers import Scorer
from .tasks import Task


# Errors we treat as transient. Rate limits, timeouts, and connection
# resets all fit; everything else (auth, bad request, code bug) is
# treated as a hard failure to fail-fast on the agent or task side.
_RETRYABLE_PATTERNS = (
    "rate limit",
    "ratelimit",
    "429",
    "timeout",
    "timed out",
    "connection",
    "temporarily",
    "503",
    "502",
)


def is_retryable_error(error: str) -> bool:
    if not error:
        return False
    e = error.lower()
    return any(p in e for p in _RETRYABLE_PATTERNS)


ProgressStatus = Literal["pass", "fail", "error", "skip"]
ProgressCallback = Callable[[ProgressStatus, Task, Architecture, str, RunRecord | None], None]


@dataclass
class SweepResult:
    runs: list[RunRecord]
    skipped: int
    total: int
    errors_by_kind: Counter = field(default_factory=Counter)

    @property
    def attempted(self) -> int:
        return len(self.runs)

    @property
    def completed(self) -> int:
        return sum(1 for r in self.runs if r.completed)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.runs if r.success)

    def completion_rate(self) -> float:
        denom = self.attempted or 1
        return self.completed / denom

    def pass_rate(self) -> float:
        denom = self.completed or 1
        return self.passed / denom


def existing_complete_keys(store: SQLiteStore) -> set[tuple[str, str, str]]:
    """Set of (task_id, architecture, backend) tuples that already have a
    completed run in the store. Used by ``resume=True`` to skip them."""
    return {
        (r.task_id, r.architecture, r.backend)
        for r in store.fetch_runs()
        if r.completed
    }


def run_sweep(
    tasks: list[Task],
    architectures: list[Architecture],
    backends: list[str],
    *,
    llm_factory: Callable[[str], BaseChatModel],
    tool_factory: Callable[[str], list[BaseTool]],
    price_factory: Callable[[str], tuple[float, float]] = lambda _b: (0.0, 0.0),
    store: SQLiteStore,
    scorer: Scorer | None = None,
    max_retries: int = 2,
    backoff_base: float = 2.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    resume: bool = True,
    on_progress: ProgressCallback | None = None,
) -> SweepResult:
    """Run the full (tasks × architectures × backends) matrix with retry.

    - ``resume=True``: skip any (task, arch, backend) that already has a
      completed run in ``store``. Failed runs are retried on the next
      pass (they're still in the store as forensic rows, but a new
      attempt gets a new row).
    - ``max_retries`` only applies to retryable errors (rate limit / 429
      / timeout / connection). Hard failures fall through immediately.
    - ``on_progress`` is invoked once per (task, arch, backend) with one
      of: ``skip`` (already complete), ``pass`` (scored correct),
      ``fail`` (completed but scored wrong), ``error`` (didn't complete).
    """
    existing = existing_complete_keys(store) if resume else set()
    total = len(tasks) * len(architectures) * len(backends)
    runs: list[RunRecord] = []
    skipped = 0
    errors_by_kind: Counter = Counter()

    for backend in backends:
        llm = llm_factory(backend)
        tools = tool_factory(backend)
        in_p, out_p = price_factory(backend)

        for arch in architectures:
            for task in tasks:
                key = (task.id, arch, backend)
                if key in existing:
                    skipped += 1
                    if on_progress:
                        on_progress("skip", task, arch, backend, None)
                    continue

                run: RunRecord | None = None
                for attempt in range(max_retries + 1):
                    run = run_one(
                        task, arch, backend,
                        llm=llm, tools=tools, store=store,
                        input_price_per_million=in_p,
                        output_price_per_million=out_p,
                        scorer=scorer,
                    )
                    if run.completed or not is_retryable_error(run.error):
                        break
                    if attempt < max_retries:
                        sleep_fn(backoff_base ** attempt)

                assert run is not None
                runs.append(run)

                if not run.completed:
                    kind = run.error.split(":", 1)[0] if run.error else "no_answer"
                    errors_by_kind[kind] += 1

                if on_progress:
                    if not run.completed:
                        on_progress("error", task, arch, backend, run)
                    elif run.success:
                        on_progress("pass", task, arch, backend, run)
                    else:
                        on_progress("fail", task, arch, backend, run)

    return SweepResult(
        runs=runs,
        skipped=skipped,
        total=total,
        errors_by_kind=errors_by_kind,
    )


def summarize(result: SweepResult, runs_all: list[RunRecord] | None = None) -> str:
    """Render a small text summary. ``runs_all`` defaults to the new runs;
    pass the store's full set to summarize across resumed + new."""
    runs = runs_all if runs_all is not None else result.runs
    if not runs:
        return "(no runs)"

    n = len(runs)
    done = sum(1 for r in runs if r.completed)
    passed = sum(1 for r in runs if r.success)

    lines = [
        f"total runs:     {n}",
        f"completed:      {done}/{n} ({done/n:.0%})",
        f"scored pass:    {passed}/{done if done else 1} ({passed/(done or 1):.0%}) of completed",
        f"skipped (resume): {result.skipped}",
    ]

    by_arch: Counter = Counter()
    by_arch_done: Counter = Counter()
    by_arch_pass: Counter = Counter()
    by_be: Counter = Counter()
    by_be_done: Counter = Counter()
    by_be_pass: Counter = Counter()
    for r in runs:
        by_arch[r.architecture] += 1
        by_be[r.backend] += 1
        if r.completed:
            by_arch_done[r.architecture] += 1
            by_be_done[r.backend] += 1
        if r.success:
            by_arch_pass[r.architecture] += 1
            by_be_pass[r.backend] += 1

    lines.append("")
    lines.append("by architecture:")
    for arch, n_arch in sorted(by_arch.items()):
        lines.append(
            f"  {arch:14} {by_arch_done[arch]:>3}/{n_arch:<3} done   "
            f"{by_arch_pass[arch]:>3} pass"
        )
    lines.append("")
    lines.append("by backend:")
    for be, n_be in sorted(by_be.items()):
        lines.append(
            f"  {be:14} {by_be_done[be]:>3}/{n_be:<3} done   "
            f"{by_be_pass[be]:>3} pass"
        )

    if result.errors_by_kind:
        lines.append("")
        lines.append("errors by kind (new runs only):")
        for kind, count in result.errors_by_kind.most_common():
            lines.append(f"  {kind:30} {count}")

    return "\n".join(lines)
