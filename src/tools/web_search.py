from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from .errors import ToolError


@dataclass(frozen=True)
class SearchHit:
    title: str
    url: str
    snippet: str


class _DDGSLike(Protocol):
    def text(self, query: str, max_results: int = ...) -> Any: ...


def web_search(
    query: str,
    *,
    max_results: int = 5,
    client: _DDGSLike | None = None,
) -> list[SearchHit]:
    """Query DuckDuckGo and return a list of ``SearchHit``.

    ``client`` is injectable for tests; production code passes ``None``
    and lets the function instantiate ``duckduckgo_search.DDGS``.
    """
    if not query.strip():
        raise ToolError("web_search: empty query")
    if client is None:
        from duckduckgo_search import DDGS

        client = DDGS()
    try:
        raw = list(client.text(query, max_results=max_results))
    except Exception as exc:
        raise ToolError(f"web_search: backend error: {exc}") from exc

    hits: list[SearchHit] = []
    for item in raw:
        hits.append(
            SearchHit(
                title=item.get("title", ""),
                url=item.get("href") or item.get("url", ""),
                snippet=item.get("body") or item.get("snippet", ""),
            )
        )
    return hits
