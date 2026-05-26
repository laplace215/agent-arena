"""Evaluation runner and scoring package."""

from .runner import ARCHITECTURES, Architecture, run_matrix, run_one
from .sweep import (
    SweepResult,
    existing_complete_keys,
    is_retryable_error,
    run_sweep,
    summarize,
)
from .scorers import (
    RULE_SCORERS,
    Score,
    Scorer,
    contains_any_scorer,
    contains_scorer,
    exact_scorer,
    make_judge_scorer,
    score_answer,
)
from .tasks import Task, load_tasks
from .validate import (
    EXPECTED_CATEGORY_COUNTS,
    KNOWN_SCORERS,
    KNOWN_TOOLS,
    validate_file,
    validate_tasks,
)

__all__ = [
    "ARCHITECTURES",
    "Architecture",
    "EXPECTED_CATEGORY_COUNTS",
    "KNOWN_SCORERS",
    "KNOWN_TOOLS",
    "RULE_SCORERS",
    "Score",
    "Scorer",
    "SweepResult",
    "Task",
    "existing_complete_keys",
    "is_retryable_error",
    "run_sweep",
    "summarize",
    "contains_any_scorer",
    "contains_scorer",
    "exact_scorer",
    "load_tasks",
    "make_judge_scorer",
    "run_matrix",
    "run_one",
    "score_answer",
    "validate_file",
    "validate_tasks",
]
