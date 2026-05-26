from __future__ import annotations

from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr


class StubChatModel(BaseChatModel):
    """Minimal BaseChatModel that returns pre-canned ``AIMessage`` responses
    in order. The last response is replayed if the model is invoked again.

    ``bind_tools`` is a no-op: callers pre-craft any tool_calls in the
    canned responses, so the stub does not need to inspect tool schemas."""

    responses: list[AIMessage]
    _calls: int = PrivateAttr(default=0)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        idx = min(self._calls, len(self.responses) - 1)
        self._calls += 1
        return ChatResult(generations=[ChatGeneration(message=self.responses[idx])])

    def bind_tools(self, tools: list[Any], **kwargs: Any) -> "StubChatModel":  # type: ignore[override]
        return self

    @property
    def _llm_type(self) -> str:
        return "stub"
