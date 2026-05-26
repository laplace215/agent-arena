from __future__ import annotations

from typing import Callable, Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool

from src.agents import run_multi_agent, run_react, run_single_llm
from src.trace.logger import RunRecorder
from src.trace.models import RunRecord
from src.trace.store import SQLiteStore

from .scorers import Scorer
from .tasks import Task


Architecture = Literal["single_llm", "react", "multi_agent"]
ARCHITECTURES: tuple[Architecture, ...] = ("single_llm", "react", "multi_agent")


def run_one(
    task: Task,
    architecture: Architecture,
    backend: str,
    *,
    llm: BaseChatModel,
    tools: list[BaseTool],
    store: SQLiteStore | None = None,
    input_price_per_million: float = 0.0,
    output_price_per_million: float = 0.0,
    scorer: Scorer | None = None,
) -> RunRecord:
    """Run one (task, architecture, backend), score it, persist its trace.

    ``completed`` = agent produced a non-empty answer without raising.
    ``success``   = scorer returned passed=True (or == completed when no
    scorer is provided). Score details (scorer name, reason, value) land
    in ``run.extra``.
    """
    recorder = RunRecorder(
        task_id=task.id,
        architecture=architecture,
        backend=backend,
        input_price_per_million=input_price_per_million,
        output_price_per_million=output_price_per_million,
    )

    final_answer = ""
    error = ""
    try:
        with recorder:
            if architecture == "single_llm":
                final_answer = run_single_llm(
                    task.question, llm=llm, tools=tools,
                    callbacks=recorder.callbacks,
                ).final_answer
            elif architecture == "react":
                final_answer = run_react(
                    task.question, llm=llm, tools=tools,
                    callbacks=recorder.callbacks,
                ).final_answer
            elif architecture == "multi_agent":
                final_answer = run_multi_agent(
                    task.question, llm=llm, tools=tools,
                    callbacks=recorder.callbacks,
                ).final_answer
            else:
                raise ValueError(f"unknown architecture: {architecture!r}")
    except Exception as exc:  # noqa: BLE001 — record failures rather than abort the matrix
        error = f"{type(exc).__name__}: {exc}"

    completed = bool(final_answer) and not error
    extra: dict[str, object] = {}
    if scorer is not None and completed:
        score = scorer(task, final_answer)
        success = score.passed
        extra = {
            "scorer": score.scorer,
            "score_value": score.value,
            "score_reason": score.reason,
        }
    else:
        success = completed
        if scorer is not None and not completed:
            extra = {"scorer": "skipped", "score_value": 0.0,
                     "score_reason": "not completed"}

    run, steps = recorder.build_record(
        final_answer=final_answer,
        success=success,
        error=error,
        completed=completed,
        extra=extra,
    )
    if store is not None:
        store.insert_run(run, steps)
    return run


def run_matrix(
    tasks: list[Task],
    architectures: list[Architecture],
    backends: list[str],
    *,
    llm_factory: Callable[[str], BaseChatModel],
    tool_factory: Callable[[str], list[BaseTool]],
    price_factory: Callable[[str], tuple[float, float]] = lambda _b: (0.0, 0.0),
    store: SQLiteStore | None = None,
    scorer: Scorer | None = None,
) -> list[RunRecord]:
    """Run all (task × architecture × backend) combinations.

    Factories take the backend name so callers can swap a real
    ``build_llm("openai")`` for a stub in tests without changing this
    function.
    """
    out: list[RunRecord] = []
    for backend in backends:
        llm = llm_factory(backend)
        tools = tool_factory(backend)
        in_price, out_price = price_factory(backend)
        for architecture in architectures:
            for task in tasks:
                out.append(
                    run_one(
                        task,
                        architecture,
                        backend,
                        llm=llm,
                        tools=tools,
                        store=store,
                        input_price_per_million=in_price,
                        output_price_per_million=out_price,
                        scorer=scorer,
                    )
                )
    return out
