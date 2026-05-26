from __future__ import annotations

from langchain_core.messages import AIMessage

from src.eval import Task, score_answer
from src.eval.scorers import (
    contains_any_scorer,
    contains_scorer,
    exact_scorer,
    make_judge_scorer,
)
from tests._stub_llm import StubChatModel


def _task(scoring: str, ground_truth, question: str = "q") -> Task:
    return Task(id="T", question=question, ground_truth=ground_truth, scoring=scoring)


# ---------- exact ---------------------------------------------------------

def test_exact_matches_after_normalization() -> None:
    t = _task("exact", "Paris")
    assert exact_scorer(t, "paris").passed is True
    assert exact_scorer(t, "  PARIS  ").passed is True
    assert exact_scorer(t, "Paris, France").passed is False


def test_exact_rejects_non_string_ground_truth() -> None:
    t = _task("exact", ["Paris"])
    score = exact_scorer(t, "Paris")
    assert score.passed is False
    assert "must be str" in score.reason


# ---------- contains ------------------------------------------------------

def test_contains_substring_case_insensitive() -> None:
    t = _task("contains", "Paris")
    assert contains_scorer(t, "The capital is Paris.").passed is True
    assert contains_scorer(t, "the capital is paris").passed is True
    assert contains_scorer(t, "Lyon").passed is False


# ---------- contains_any --------------------------------------------------

def test_contains_any_matches_first_hit() -> None:
    t = _task("contains_any", ["zero", "0", "none"])
    score = contains_any_scorer(t, "The Sun has 0 moons.")
    assert score.passed is True
    assert "0" in score.reason

    score = contains_any_scorer(t, "no satellites at all")
    assert score.passed is False


def test_contains_any_rejects_string_ground_truth() -> None:
    t = _task("contains_any", "single string")
    score = contains_any_scorer(t, "single string here")
    assert score.passed is False
    assert "must be list" in score.reason


# ---------- judge ---------------------------------------------------------

def test_judge_pass_when_response_starts_with_pass() -> None:
    judge = StubChatModel(responses=[AIMessage(content="PASS — agrees with reference.")])
    t = _task("judge", "Paris")
    score = make_judge_scorer(judge)(t, "Paris")
    assert score.passed is True
    assert "PASS" in score.reason


def test_judge_fail_when_response_starts_with_fail() -> None:
    judge = StubChatModel(responses=[AIMessage(content="FAIL: agent said Lyon.")])
    t = _task("judge", "Paris")
    score = make_judge_scorer(judge)(t, "Lyon")
    assert score.passed is False


def test_judge_empty_answer_short_circuits() -> None:
    judge = StubChatModel(responses=[AIMessage(content="PASS")])
    t = _task("judge", "anything")
    score = make_judge_scorer(judge)(t, "")
    assert score.passed is False
    assert "empty answer" in score.reason


def test_judge_unparseable_falls_back_to_fail() -> None:
    judge = StubChatModel(responses=[AIMessage(content="hmm not sure")])
    t = _task("judge", "Paris")
    score = make_judge_scorer(judge)(t, "Paris")
    assert score.passed is False
    assert "unparseable" in score.reason


# ---------- dispatch ------------------------------------------------------

def test_score_answer_dispatches_by_scoring_field() -> None:
    assert score_answer(_task("contains", "x"), "xx").passed is True
    assert score_answer(_task("exact", "x"), "x").passed is True
    assert score_answer(_task("contains_any", ["a", "b"]), "z").passed is False


def test_score_answer_judge_without_llm_fails_clearly() -> None:
    score = score_answer(_task("judge", "x"), "x")
    assert score.passed is False
    assert "no judge llm provided" in score.reason


def test_score_answer_unknown_scorer_fails_clearly() -> None:
    score = score_answer(_task("bogus", "x"), "x")
    assert score.passed is False
    assert "unknown scorer" in score.reason
