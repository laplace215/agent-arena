# Day 2 Log

Date: 2026-05-25

## Completed

Implemented the five tools under `src/tools/`:

| Tool | Implementation | Failure → `ToolError` |
|---|---|---|
| `calculator` | `sympy.sympify` | empty input / unparseable expression |
| `file_io` | stdlib `pathlib` with `allowed_root` sandbox | path escapes root, missing file, missing content for write |
| `code_exec` | `subprocess.run` + optional `firejail` wrap (via `AGENT_ARENA_USE_FIREJAIL=1`) | timeout, firejail missing when requested |
| `web_search` | `duckduckgo_search.DDGS` with injectable `client` for tests | empty query, backend exception |
| `kg_retrieve` | `KGBackend` protocol + `InMemoryBackend` token-overlap stub | empty query, non-positive `top_k` |

Shared:

- `src/tools/errors.py` — single `ToolError` exception used by every tool.
- `src/tools/__init__.py` — exports all tools and dataclasses (`CodeResult`, `SearchHit`, `Triple`, `KGBackend`, `InMemoryBackend`).

## Design decisions

- **No langchain wrapping yet.** Tools are plain Python callables. Day 3 will wrap them with langchain `Tool` / `StructuredTool` when binding to agents — keeps Day 2 testable without an LLM.
- **Dependency injection for I/O-bound tools.** `web_search` accepts an optional `client`, `kg_retrieve` requires a `backend`. This lets every test run offline; no network, no Chroma.
- **`file_io` sandbox via `Path.resolve().relative_to(root)`.** Catches both `../escape` and absolute-path escapes in one check.
- **`code_exec` reuses `sys.executable`.** So subprocesses inherit the same `.venv` interpreter that's running pytest. Firejail wrap is opt-in via env var; defaults off because the host doesn't ship firejail.
- **Chroma-backed KG is deferred.** `InMemoryBackend` is enough for Day 3 agent smoke tests; the real `ChromaBackend` will be added when CoDe-KG triples are exported.

## Verification

```bash
.venv/bin/python -m pytest -v
```

Result: **26 passed in 0.88s** (24 new + 2 from Day 1).

Per-tool test counts:

| Tool | Tests |
|---|---|
| `calculator` | 5 |
| `file_io` | 7 |
| `code_exec` | 4 |
| `web_search` | 4 |
| `kg_retrieve` | 4 |

## Still Not Verified

- Live DuckDuckGo call — only the injected fake is exercised.
- Live Chroma store — `InMemoryBackend` only.
- `firejail` wrap — not installed on host; code path tested by inspection only.

## Next Step

Day 3: implement Arch-1 (Single-LLM) and Arch-2 (ReAct) agents in `src/agents/`,
binding the Day-2 tools into a langchain/langgraph tool list. Verify on one
hand-written task.
