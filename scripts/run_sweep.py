#!/usr/bin/env python3
"""Full sweep runner: 50 tasks × 3 archs × N backends.

Resumable: re-run skips (task_id, architecture, backend) tuples that
already have a completed row in the SQLite store. Retries transient
errors (rate-limit / 429 / timeout / connection) up to ``--retries``
times with exponential backoff.

For Day-8 acceptance ("at least 80% completed"), run against real
backends once .env is configured:

    .venv/bin/python scripts/run_sweep.py --backends openai mixtral --score

Until then, ``--backends stub`` validates the pipeline end-to-end on a
deterministic stub LLM.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from langchain_core.language_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402

from src.agents import build_tools  # noqa: E402
from src.eval import (  # noqa: E402
    ARCHITECTURES,
    load_tasks,
    run_sweep,
    score_answer,
    summarize,
)
from src.eval.scorers import make_judge_scorer  # noqa: E402
from src.llm import build_llm, get_backend_config  # noqa: E402
from src.trace import SQLiteStore  # noqa: E402


_STUB_REPLY = AIMessage(content="stub answer: 42")
_STUB_JUDGE_REPLY = AIMessage(content="PASS — stub judge always passes.")


class _StubLLM(BaseChatModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # type: ignore[override]
        from langchain_core.outputs import ChatGeneration, ChatResult
        return ChatResult(generations=[ChatGeneration(message=_STUB_REPLY)])

    def bind_tools(self, tools, **kwargs):  # type: ignore[override]
        return self

    @property
    def _llm_type(self) -> str:
        return "sweep-stub"


class _StubJudge(BaseChatModel):
    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # type: ignore[override]
        from langchain_core.outputs import ChatGeneration, ChatResult
        return ChatResult(generations=[ChatGeneration(message=_STUB_JUDGE_REPLY)])

    @property
    def _llm_type(self) -> str:
        return "sweep-stub-judge"


def _llm_for(backend: str) -> BaseChatModel:
    if backend == "stub":
        return _StubLLM()
    return build_llm(backend)  # type: ignore[arg-type]


def _prices_for(backend: str) -> tuple[float, float]:
    if backend == "stub":
        return (0.0, 0.0)
    cfg = get_backend_config(backend)  # type: ignore[arg-type]
    return (cfg.input_price_per_million, cfg.output_price_per_million)


def _make_progress(verbose: bool, total: int):
    n = {"i": 0}

    def cb(status, task, arch, backend, run):
        n["i"] += 1
        mark = {"pass": "✓", "fail": "✗", "error": "!", "skip": "·"}[status]
        if not verbose and status == "skip":
            return
        prefix = f"[{n['i']:>3}/{total}] {mark}"
        detail = f"{task.id:>5} {arch:14} {backend:8}"
        if run and run.error and status == "error":
            detail += f"  err: {run.error[:70]}"
        elif run and status == "fail":
            detail += f"  scored fail"
        print(f"{prefix} {detail}", flush=True)

    return cb


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--tasks", type=Path, default=ROOT / "tasks" / "tasks.jsonl",
    )
    parser.add_argument(
        "--backends", nargs="+", default=["stub"],
        choices=["stub", "openai", "mixtral"],
    )
    parser.add_argument(
        "--architectures", nargs="+", default=list(ARCHITECTURES),
        choices=list(ARCHITECTURES),
    )
    parser.add_argument(
        "--db", type=Path, default=ROOT / "data" / "sweep.sqlite",
    )
    parser.add_argument(
        "--sandbox", type=Path, default=None,
        help="Sandbox root for file_io_tool. Defaults to a temp dir.",
    )
    parser.add_argument("--limit", type=int, default=None,
                        help="Run only the first N tasks (smoke).")
    parser.add_argument("--no-resume", action="store_true",
                        help="Re-run all combinations even if already completed.")
    parser.add_argument("--no-score", action="store_true",
                        help="Skip scoring; treat completed as success.")
    parser.add_argument(
        "--judge", choices=["none", "stub", "openai", "mixtral"], default="stub",
    )
    parser.add_argument("--retries", type=int, default=2)
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Also print skip lines.")
    args = parser.parse_args()

    tasks = load_tasks(args.tasks)
    if args.limit is not None:
        tasks = tasks[: args.limit]

    sandbox = args.sandbox or Path(tempfile.mkdtemp(prefix="agent_arena_sweep_"))
    sandbox.mkdir(parents=True, exist_ok=True)
    tools = build_tools(allowed_root=sandbox)

    if args.no_score:
        scorer = None
    else:
        if args.judge == "none":
            judge_llm = None
        elif args.judge == "stub":
            judge_llm = _StubJudge()
        else:
            judge_llm = build_llm(args.judge)  # type: ignore[arg-type]
        scorer = lambda t, a: score_answer(t, a, judge_llm=judge_llm)

    store = SQLiteStore(str(args.db))
    total = len(tasks) * len(args.architectures) * len(args.backends)
    print(f"Sweep: {len(tasks)} tasks × {len(args.architectures)} archs × "
          f"{len(args.backends)} backends = {total} runs")
    print(f"  store={args.db} sandbox={sandbox} resume={not args.no_resume}")
    print()

    started = time.time()
    result = run_sweep(
        tasks,
        list(args.architectures),
        list(args.backends),
        llm_factory=_llm_for,
        tool_factory=lambda _b: tools,
        price_factory=_prices_for,
        store=store,
        scorer=scorer,
        max_retries=args.retries,
        resume=not args.no_resume,
        on_progress=_make_progress(args.verbose, total),
    )
    elapsed = time.time() - started

    print()
    print(summarize(result, runs_all=store.fetch_runs()))
    print()
    print(f"Wall time (new runs only): {elapsed:.1f}s "
          f"({elapsed / (result.attempted or 1):.2f}s/run avg)")

    # Day-8 acceptance: at least 80% of attempted runs complete.
    if result.attempted == 0:
        print("\nNothing to do (all combinations already complete).")
        return 0
    rate = result.completion_rate()
    threshold = 0.80
    if rate >= threshold:
        print(f"\nAcceptance: completion {rate:.0%} ≥ {threshold:.0%} ✓")
        return 0
    print(f"\nAcceptance: completion {rate:.0%} < {threshold:.0%} ✗")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
