from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class StepRecord:
    """One LLM or tool call within a run."""

    run_id: str
    idx: int
    kind: str  # "llm" | "tool"
    name: str
    started_at: float
    ended_at: float
    latency_s: float
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    output_preview: str = ""
    error: str = ""


@dataclass
class RunRecord:
    """One (task, architecture, backend) execution."""

    id: str
    task_id: str
    architecture: str
    backend: str
    started_at: float
    ended_at: float
    latency_s: float
    llm_call_count: int = 0
    tool_call_count: int = 0
    tool_failure_count: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    step_count: int = 0
    final_answer: str = ""
    completed: bool = False  # produced a non-empty answer without raising
    success: bool = False    # scored correct (or == completed when no scorer)
    error: str = ""
    extra: dict = field(default_factory=dict)
