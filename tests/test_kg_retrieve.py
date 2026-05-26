from __future__ import annotations

import pytest

from src.tools import InMemoryBackend, ToolError, Triple, kg_retrieve


def _backend() -> InMemoryBackend:
    return InMemoryBackend([
        Triple("Trane", "headquartered_in", "Davidson"),
        Triple("Davidson", "in_state", "North Carolina"),
        Triple("Apple", "headquartered_in", "Cupertino"),
    ])


def test_returns_best_match_first() -> None:
    hits = kg_retrieve("Trane headquartered", backend=_backend(), top_k=2)
    assert hits[0] == Triple("Trane", "headquartered_in", "Davidson")
    assert len(hits) <= 2


def test_unmatched_query_returns_empty() -> None:
    hits = kg_retrieve("nonexistent term", backend=_backend(), top_k=5)
    assert hits == []


def test_top_k_must_be_positive() -> None:
    with pytest.raises(ToolError, match="top_k"):
        kg_retrieve("x", backend=_backend(), top_k=0)


def test_empty_query_rejected() -> None:
    with pytest.raises(ToolError, match="empty"):
        kg_retrieve("   ", backend=_backend())
