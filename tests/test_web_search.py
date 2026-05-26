from __future__ import annotations

from typing import Any

import pytest

from src.tools import SearchHit, ToolError, web_search


class _FakeDDGS:
    def __init__(self, items: list[dict[str, Any]]) -> None:
        self.items = items
        self.last_query: str | None = None
        self.last_max: int | None = None

    def text(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        self.last_query = query
        self.last_max = max_results
        return self.items


def test_returns_hits() -> None:
    fake = _FakeDDGS([
        {"title": "T1", "href": "https://a", "body": "snip1"},
        {"title": "T2", "href": "https://b", "body": "snip2"},
    ])
    hits = web_search("python", max_results=2, client=fake)
    assert hits == [
        SearchHit(title="T1", url="https://a", snippet="snip1"),
        SearchHit(title="T2", url="https://b", snippet="snip2"),
    ]
    assert fake.last_query == "python"
    assert fake.last_max == 2


def test_handles_url_key_variant() -> None:
    fake = _FakeDDGS([{"title": "T", "url": "https://x", "snippet": "s"}])
    hits = web_search("q", client=fake)
    assert hits == [SearchHit(title="T", url="https://x", snippet="s")]


def test_empty_query_rejected() -> None:
    with pytest.raises(ToolError, match="empty"):
        web_search("   ", client=_FakeDDGS([]))


def test_backend_error_wrapped() -> None:
    class Broken:
        def text(self, *a: Any, **kw: Any) -> Any:
            raise RuntimeError("rate limited")

    with pytest.raises(ToolError, match="backend error"):
        web_search("x", client=Broken())
