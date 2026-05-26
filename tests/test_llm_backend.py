from __future__ import annotations

import pytest

from src.llm.config import get_backend_config
from src.llm.backend import build_llm


def test_backend_config_defaults() -> None:
    openai = get_backend_config("openai")
    mixtral = get_backend_config("mixtral")

    assert openai.model
    assert mixtral.model
    assert openai.input_price_per_million > 0
    assert mixtral.input_price_per_million == 0


def test_build_llm_reports_missing_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        build_llm("openai")
