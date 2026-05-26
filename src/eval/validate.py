from __future__ import annotations

from collections import Counter
from pathlib import Path

from .tasks import Task, load_tasks


KNOWN_TOOLS = {
    "calculator_tool",
    "file_io_tool",
    "code_exec_tool",
    "web_search_tool",
    "kg_retrieve_tool",
}

KNOWN_SCORERS = {"exact", "contains", "contains_any", "judge"}

EXPECTED_CATEGORY_COUNTS = {
    "information_retrieval": 12,
    "multi_hop": 10,
    "code_data": 10,
    "tool_combination": 8,
    "trap_ambiguity": 10,
}


def validate_tasks(
    tasks: list[Task],
    *,
    expected_counts: dict[str, int] | None = None,
) -> list[str]:
    """Return a list of human-readable validation errors. Empty list = OK."""
    errors: list[str] = []
    counts = Counter(t.category for t in tasks)
    targets = expected_counts if expected_counts is not None else EXPECTED_CATEGORY_COUNTS

    # Unique IDs
    seen: set[str] = set()
    for t in tasks:
        if t.id in seen:
            errors.append(f"duplicate id: {t.id}")
        seen.add(t.id)

    # Per-task schema
    for t in tasks:
        if not t.question.strip():
            errors.append(f"{t.id}: empty question")
        if t.scoring not in KNOWN_SCORERS:
            errors.append(f"{t.id}: unknown scoring {t.scoring!r}")
        for tool in t.required_tools:
            if tool not in KNOWN_TOOLS:
                errors.append(f"{t.id}: unknown required_tool {tool!r}")
        if t.scoring == "contains_any" and not isinstance(t.ground_truth, list):
            errors.append(
                f"{t.id}: scoring='contains_any' requires list ground_truth, "
                f"got {type(t.ground_truth).__name__}"
            )
        if t.scoring in {"contains", "exact"} and not isinstance(t.ground_truth, str):
            errors.append(
                f"{t.id}: scoring={t.scoring!r} requires string ground_truth, "
                f"got {type(t.ground_truth).__name__}"
            )

    # Category distribution
    for category, expected in targets.items():
        got = counts.get(category, 0)
        if got != expected:
            errors.append(f"category {category!r}: expected {expected}, got {got}")
    extra = set(counts) - set(targets)
    for category in sorted(extra):
        errors.append(f"unexpected category {category!r}: {counts[category]} tasks")

    return errors


def validate_file(path: str | Path) -> list[str]:
    return validate_tasks(load_tasks(path))
