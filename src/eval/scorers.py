from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage

from .tasks import Task


@dataclass
class Score:
    passed: bool
    value: float          # 0.0 or 1.0 for binary scorers; reserved for future graded scoring
    scorer: str           # "exact" | "contains" | "contains_any" | "judge"
    reason: str = ""


Scorer = Callable[[Task, str], Score]


def _normalize(s: str) -> str:
    return s.strip().lower()


def _preview(s: str, n: int = 80) -> str:
    s = s.strip()
    return s if len(s) <= n else s[:n] + "…"


def exact_scorer(task: Task, answer: str) -> Score:
    gt = task.ground_truth
    if not isinstance(gt, str):
        return Score(False, 0.0, "exact",
                     f"ground_truth must be str, got {type(gt).__name__}")
    ok = _normalize(answer) == _normalize(gt)
    return Score(ok, 1.0 if ok else 0.0, "exact",
                 "" if ok else f"expected {gt!r}, got {_preview(answer)!r}")


def contains_scorer(task: Task, answer: str) -> Score:
    gt = task.ground_truth
    if not isinstance(gt, str):
        return Score(False, 0.0, "contains",
                     f"ground_truth must be str, got {type(gt).__name__}")
    ok = _normalize(gt) in _normalize(answer)
    return Score(ok, 1.0 if ok else 0.0, "contains",
                 "" if ok else f"{gt!r} not in {_preview(answer)!r}")


def contains_any_scorer(task: Task, answer: str) -> Score:
    gt = task.ground_truth
    if not isinstance(gt, list):
        return Score(False, 0.0, "contains_any",
                     f"ground_truth must be list, got {type(gt).__name__}")
    norm = _normalize(answer)
    hit = next((item for item in gt if _normalize(str(item)) in norm), None)
    if hit is not None:
        return Score(True, 1.0, "contains_any", f"matched {hit!r}")
    return Score(False, 0.0, "contains_any",
                 f"none of {gt!r} in {_preview(answer)!r}")


JUDGE_PROMPT = """You are an evaluator. Decide if the agent's answer is correct for the question, using the reference answer as ground truth.

Question: {question}
Reference answer: {ground_truth}
Agent's answer: {answer}

Reply with exactly one line starting with PASS or FAIL, followed by a brief reason."""


def make_judge_scorer(judge_llm: BaseChatModel) -> Scorer:
    """Returns a Scorer closing over the judge LLM."""

    def judge_scorer(task: Task, answer: str) -> Score:
        if not answer.strip():
            return Score(False, 0.0, "judge", "empty answer")
        prompt = JUDGE_PROMPT.format(
            question=task.question,
            ground_truth=task.ground_truth,
            answer=answer,
        )
        msg = judge_llm.invoke([HumanMessage(content=prompt)])
        text = _as_text(msg.content).strip()
        if not text:
            return Score(False, 0.0, "judge", "empty judge response")
        head = text.split()[0].rstrip(":,.").upper()
        if head == "PASS":
            return Score(True, 1.0, "judge", _preview(text, 160))
        if head == "FAIL":
            return Score(False, 0.0, "judge", _preview(text, 160))
        upper = text.upper()
        has_pass, has_fail = "PASS" in upper, "FAIL" in upper
        if has_pass and not has_fail:
            return Score(True, 1.0, "judge", _preview(text, 160))
        if has_fail and not has_pass:
            return Score(False, 0.0, "judge", _preview(text, 160))
        return Score(False, 0.0, "judge", f"unparseable: {_preview(text, 120)}")

    return judge_scorer


RULE_SCORERS: dict[str, Scorer] = {
    "exact": exact_scorer,
    "contains": contains_scorer,
    "contains_any": contains_any_scorer,
}


def score_answer(
    task: Task,
    answer: str,
    *,
    judge_llm: BaseChatModel | None = None,
) -> Score:
    """Dispatch on task.scoring. ``judge`` requires ``judge_llm``."""
    if task.scoring in RULE_SCORERS:
        return RULE_SCORERS[task.scoring](task, answer)
    if task.scoring == "judge":
        if judge_llm is None:
            return Score(False, 0.0, "judge", "no judge llm provided")
        return make_judge_scorer(judge_llm)(task, answer)
    return Score(False, 0.0, task.scoring, f"unknown scorer: {task.scoring!r}")


def _as_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for chunk in content:
            if isinstance(chunk, dict) and "text" in chunk:
                parts.append(chunk["text"])
            else:
                parts.append(str(chunk))
        return "".join(parts)
    return str(content)
