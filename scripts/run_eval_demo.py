#!/usr/bin/env python3
"""Demo runner for the 5-task demo set.

By default uses a deterministic stub LLM (no network, no API key) so the
trace + storage + scoring pipeline can be exercised end-to-end. Pass
``--backend openai`` or ``--backend mixtral`` for a real backend once
``.env`` is configured.

Add ``--score`` to run the per-task scorers (Day 7) and print pass/fail.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from langchain_core.language_models import BaseChatModel  # noqa: E402
from langchain_core.messages import AIMessage  # noqa: E402

from src.agents import build_tools  # noqa: E402
from src.eval import ARCHITECTURES, load_tasks, run_matrix, score_answer  # noqa: E402
from src.eval.scorers import make_judge_scorer  # noqa: E402
from src.llm import build_llm, get_backend_config  # noqa: E402
from src.trace import SQLiteStore  # noqa: E402


_STUB_REPLY = AIMessage(content="stub answer: 42")
_STUB_JUDGE_REPLY = AIMessage(content="PASS — stub judge always passes for demo wiring.")


class _StubLLM(BaseChatModel):
    """``--backend stub`` LLM: always "stub answer: 42", no tool calls."""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # type: ignore[override]
        from langchain_core.outputs import ChatGeneration, ChatResult
        return ChatResult(generations=[ChatGeneration(message=_STUB_REPLY)])

    def bind_tools(self, tools, **kwargs):  # type: ignore[override]
        return self

    @property
    def _llm_type(self) -> str:
        return "demo-stub"


class _StubJudge(BaseChatModel):
    """``--judge stub`` LLM: always PASS. Lets the scoring pipeline run
    end-to-end on judge-scored tasks without a real LLM."""

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):  # type: ignore[override]
        from langchain_core.outputs import ChatGeneration, ChatResult
        return ChatResult(generations=[ChatGeneration(message=_STUB_JUDGE_REPLY)])

    @property
    def _llm_type(self) -> str:
        return "demo-stub-judge"


def _build_scorer(judge_backend: str):
    if judge_backend == "none":
        judge_llm = None
    elif judge_backend == "stub":
        judge_llm = _StubJudge()
    else:
        judge_llm = build_llm(judge_backend)  # type: ignore[arg-type]

    def scorer(task, answer):
        return score_answer(task, answer, judge_llm=judge_llm)

    return scorer


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent Arena eval demo.")
    parser.add_argument("--backend", choices=["stub", "openai", "mixtral"], default="stub")
    parser.add_argument(
        "--architectures",
        nargs="+",
        choices=list(ARCHITECTURES),
        default=["single_llm"],
    )
    parser.add_argument("--tasks", type=Path, default=ROOT / "tasks" / "demo.jsonl")
    parser.add_argument(
        "--db",
        type=Path,
        default=ROOT / "data" / "demo.sqlite",
        help="SQLite path. Use ':memory:' for ephemeral runs.",
    )
    parser.add_argument("--sandbox", type=Path, default=None)
    parser.add_argument(
        "--score",
        action="store_true",
        help="Run scorers and report PASS/FAIL instead of just completion.",
    )
    parser.add_argument(
        "--judge",
        choices=["none", "stub", "openai", "mixtral"],
        default="stub",
        help="Judge LLM for judge-scored tasks. Default 'stub' = always PASS.",
    )
    args = parser.parse_args()

    tasks = load_tasks(args.tasks)
    print(f"Loaded {len(tasks)} tasks from {args.tasks}")

    sandbox = args.sandbox or Path(tempfile.mkdtemp(prefix="agent_arena_demo_"))
    sandbox.mkdir(parents=True, exist_ok=True)
    tools = build_tools(allowed_root=sandbox)

    if args.backend == "stub":
        llm = _StubLLM()
        prices = (0.0, 0.0)
    else:
        llm = build_llm(args.backend)  # type: ignore[arg-type]
        cfg = get_backend_config(args.backend)  # type: ignore[arg-type]
        prices = (cfg.input_price_per_million, cfg.output_price_per_million)

    scorer = _build_scorer(args.judge) if args.score else None

    store = SQLiteStore(str(args.db))
    runs = run_matrix(
        tasks,
        list(args.architectures),
        [args.backend],
        llm_factory=lambda _b: llm,
        tool_factory=lambda _b: tools,
        price_factory=lambda _b: prices,
        store=store,
        scorer=scorer,
    )

    print(f"\nWrote {len(runs)} run records to {args.db}")
    header = (f"{'task':6} {'arch':14} {'backend':8} {'lat_s':>7} {'llm':>4} {'tool':>4} "
              f"{'fail':>4} {'cost':>8} {'done':>4}")
    if args.score:
        header += f" {'pass':>4} {'scorer':>12}"
    print(header)
    for r in runs:
        line = (
            f"{r.task_id:6} {r.architecture:14} {r.backend:8} {r.latency_s:7.3f} "
            f"{r.llm_call_count:>4} {r.tool_call_count:>4} {r.tool_failure_count:>4} "
            f"{r.total_cost_usd:8.5f} {'Y' if r.completed else 'N':>4}"
        )
        if args.score:
            line += (f" {'Y' if r.success else 'N':>4} "
                     f"{str(r.extra.get('scorer', '')):>12}")
        print(line)

    if args.score:
        completed = sum(1 for r in runs if r.completed)
        passed = sum(1 for r in runs if r.success)
        print(f"\nSummary: completed {completed}/{len(runs)}, scored pass {passed}/{len(runs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
