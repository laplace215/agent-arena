from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

from .models import RunRecord, StepRecord


_PREVIEW_LIMIT = 200


def _preview(text: str) -> str:
    if len(text) <= _PREVIEW_LIMIT:
        return text
    return text[:_PREVIEW_LIMIT] + "…"


@dataclass
class _Pending:
    kind: str
    name: str
    started_at: float
    input_tokens: int = 0


class TraceCollector(BaseCallbackHandler):
    """LangChain callback handler that records every LLM and tool call.

    Token usage is read from ``response.llm_output['token_usage']`` (the
    ChatOpenAI convention). If absent, counts stay 0 — fine for the stub
    LLM used in tests.
    """

    def __init__(
        self,
        *,
        input_price_per_million: float = 0.0,
        output_price_per_million: float = 0.0,
    ) -> None:
        self.input_price_per_million = input_price_per_million
        self.output_price_per_million = output_price_per_million
        self.steps: list[StepRecord] = []
        self._pending: dict[UUID, _Pending] = {}

    # ----- LLM events ---------------------------------------------------

    def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[Any]],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        self._pending[run_id] = _Pending(
            kind="llm",
            name=_serialized_name(serialized) or "chat_model",
            started_at=time.time(),
        )

    def on_llm_start(
        self,
        serialized: dict[str, Any],
        prompts: list[str],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        self._pending[run_id] = _Pending(
            kind="llm",
            name=_serialized_name(serialized) or "llm",
            started_at=time.time(),
        )

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return
        usage = (response.llm_output or {}).get("token_usage", {}) if response.llm_output else {}
        input_tokens = int(usage.get("prompt_tokens", 0))
        output_tokens = int(usage.get("completion_tokens", 0))
        cost = (
            input_tokens * self.input_price_per_million
            + output_tokens * self.output_price_per_million
        ) / 1_000_000
        text = ""
        try:
            text = response.generations[0][0].text
        except (IndexError, AttributeError):
            text = ""
        self._append(pending, output_preview=_preview(text),
                     input_tokens=input_tokens, output_tokens=output_tokens,
                     cost_usd=cost)

    def on_llm_error(
        self, error: BaseException, *, run_id: UUID, **kwargs: Any
    ) -> None:
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return
        self._append(pending, error=f"{type(error).__name__}: {error}")

    # ----- Tool events --------------------------------------------------

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        self._pending[run_id] = _Pending(
            kind="tool",
            name=_serialized_name(serialized) or "tool",
            started_at=time.time(),
        )

    def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return
        text = output if isinstance(output, str) else str(output)
        error = ""
        # ``build_tools`` wraps tool failures as "ERROR: ..." strings so the
        # agent can re-plan. Surface those in the trace as tool failures.
        if text.startswith("ERROR:"):
            error = text
        self._append(pending, output_preview=_preview(text), error=error)

    def on_tool_error(
        self, error: BaseException, *, run_id: UUID, **kwargs: Any
    ) -> None:
        pending = self._pending.pop(run_id, None)
        if pending is None:
            return
        self._append(pending, error=f"{type(error).__name__}: {error}")

    # ----- internal -----------------------------------------------------

    def _append(
        self,
        pending: _Pending,
        *,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cost_usd: float = 0.0,
        output_preview: str = "",
        error: str = "",
    ) -> None:
        ended = time.time()
        self.steps.append(
            StepRecord(
                run_id="",  # filled in by RunRecorder.build_record
                idx=len(self.steps),
                kind=pending.kind,
                name=pending.name,
                started_at=pending.started_at,
                ended_at=ended,
                latency_s=max(0.0, ended - pending.started_at),
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                cost_usd=cost_usd,
                output_preview=output_preview,
                error=error,
            )
        )


def _serialized_name(serialized: dict[str, Any] | None) -> str:
    if not serialized:
        return ""
    name = serialized.get("name")
    if name:
        return str(name)
    ident = serialized.get("id")
    if isinstance(ident, list) and ident:
        return str(ident[-1])
    return ""


@dataclass
class RunRecorder:
    """Owns a single run's timing and trace collection.

    Usage:

        recorder = RunRecorder(task_id=..., architecture=..., backend=...,
                               input_price_per_million=..., output_price_per_million=...)
        with recorder:
            agent_call(..., callbacks=recorder.callbacks)
        run, steps = recorder.build_record(final_answer=..., success=...)
    """

    task_id: str
    architecture: str
    backend: str
    input_price_per_million: float = 0.0
    output_price_per_million: float = 0.0
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    started_at: float = 0.0
    ended_at: float = 0.0
    collector: TraceCollector = field(init=False)

    def __post_init__(self) -> None:
        self.collector = TraceCollector(
            input_price_per_million=self.input_price_per_million,
            output_price_per_million=self.output_price_per_million,
        )

    def __enter__(self) -> "RunRecorder":
        self.started_at = time.time()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.ended_at = time.time()

    @property
    def callbacks(self) -> list[BaseCallbackHandler]:
        return [self.collector]

    def build_record(
        self,
        *,
        final_answer: str,
        success: bool,
        error: str = "",
        completed: bool | None = None,
        extra: dict | None = None,
    ) -> tuple[RunRecord, list[StepRecord]]:
        steps = self.collector.steps
        for i, step in enumerate(steps):
            step.run_id = self.run_id
            step.idx = i
        llm_steps = [s for s in steps if s.kind == "llm"]
        tool_steps = [s for s in steps if s.kind == "tool"]
        ended = self.ended_at or time.time()
        started = self.started_at or ended
        run = RunRecord(
            id=self.run_id,
            task_id=self.task_id,
            architecture=self.architecture,
            backend=self.backend,
            started_at=started,
            ended_at=ended,
            latency_s=max(0.0, ended - started),
            llm_call_count=len(llm_steps),
            tool_call_count=len(tool_steps),
            tool_failure_count=sum(1 for s in tool_steps if s.error),
            total_input_tokens=sum(s.input_tokens for s in llm_steps),
            total_output_tokens=sum(s.output_tokens for s in llm_steps),
            total_cost_usd=sum(s.cost_usd for s in llm_steps),
            step_count=len(steps),
            final_answer=final_answer,
            completed=success if completed is None else completed,
            success=success,
            error=error,
            extra=extra if extra is not None else {},
        )
        return run, steps
