from __future__ import annotations

from pathlib import Path

import pytest

from src.eval import (
    EXPECTED_CATEGORY_COUNTS,
    Task,
    load_tasks,
    validate_file,
    validate_tasks,
)


ROOT = Path(__file__).resolve().parents[1]
TASKS_PATH = ROOT / "tasks" / "tasks.jsonl"


def test_tasks_jsonl_exists_and_validates() -> None:
    assert TASKS_PATH.exists(), "Run scripts/build_tasks.py to generate tasks.jsonl"
    errors = validate_file(TASKS_PATH)
    assert errors == [], f"validation errors: {errors}"


def test_tasks_jsonl_has_50_tasks() -> None:
    tasks = load_tasks(TASKS_PATH)
    assert len(tasks) == 50
    assert sum(EXPECTED_CATEGORY_COUNTS.values()) == 50


def test_tasks_jsonl_ids_are_unique_and_prefixed() -> None:
    tasks = load_tasks(TASKS_PATH)
    ids = [t.id for t in tasks]
    assert len(set(ids)) == len(ids)
    # category → prefix sanity check (one of the few invariants worth pinning)
    prefix = {
        "information_retrieval": "IR",
        "multi_hop": "MH",
        "code_data": "CD",
        "tool_combination": "TC",
        "trap_ambiguity": "TA",
    }
    for t in tasks:
        assert t.id.startswith(prefix[t.category]), f"{t.id} wrong prefix for {t.category}"


def test_validator_flags_unknown_tool() -> None:
    bad = Task(id="X1", question="q", category="code_data", ground_truth="x",
               required_tools=["bogus_tool"], scoring="contains")
    # Add 49 valid placeholder tasks of correct categories so distribution passes:
    # easier — just check that the error appears among others, ignore distribution.
    errors = validate_tasks([bad])
    assert any("bogus_tool" in e for e in errors)


def test_validator_flags_wrong_ground_truth_type() -> None:
    # contains_any requires list ground_truth
    t = Task(id="X2", question="q", category="trap_ambiguity",
             ground_truth="just a string", scoring="contains_any")
    errors = validate_tasks([t])
    assert any("contains_any" in e and "list" in e for e in errors)


def test_validator_flags_missing_category() -> None:
    errors = validate_tasks([Task(id="X3", question="q", category="information_retrieval",
                                  ground_truth="x", scoring="contains")])
    # Only 1 task in IR, none in the other 4 categories → expect 5 distribution errors
    assert any("information_retrieval" in e and "expected 12" in e for e in errors)
    assert any("multi_hop" in e and "expected 10" in e for e in errors)


def test_validator_flags_duplicate_id() -> None:
    a = Task(id="DUP", question="q1", category="code_data",
             ground_truth="x", scoring="contains")
    b = Task(id="DUP", question="q2", category="code_data",
             ground_truth="y", scoring="contains")
    errors = validate_tasks([a, b])
    assert any("duplicate id: DUP" in e for e in errors)


@pytest.mark.parametrize("category,expected_count", list(EXPECTED_CATEGORY_COUNTS.items()))
def test_category_count_in_jsonl(category: str, expected_count: int) -> None:
    tasks = load_tasks(TASKS_PATH)
    got = sum(1 for t in tasks if t.category == category)
    assert got == expected_count
