from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .errors import ToolError


@dataclass(frozen=True)
class Triple:
    head: str
    relation: str
    tail: str


class KGBackend(Protocol):
    def search(self, query: str, top_k: int) -> list[Triple]: ...


class InMemoryBackend:
    """Token-overlap ranking over an in-memory triple list. Used in tests
    and as a stub before the Chroma-backed CoDe-KG store is wired in."""

    def __init__(self, triples: list[Triple]) -> None:
        self._triples = list(triples)

    def search(self, query: str, top_k: int) -> list[Triple]:
        tokens = [t for t in query.lower().split() if t]
        scored: list[tuple[int, Triple]] = []
        for triple in self._triples:
            blob = f"{triple.head} {triple.relation} {triple.tail}".lower()
            score = sum(1 for tok in tokens if tok in blob)
            if score > 0:
                scored.append((score, triple))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [t for _, t in scored[:top_k]]


def kg_retrieve(
    query: str,
    *,
    backend: KGBackend,
    top_k: int = 5,
) -> list[Triple]:
    """Retrieve the top-k triples matching ``query`` from ``backend``."""
    if not query.strip():
        raise ToolError("kg_retrieve: empty query")
    if top_k <= 0:
        raise ToolError(f"kg_retrieve: top_k must be positive, got {top_k}")
    return backend.search(query, top_k)
