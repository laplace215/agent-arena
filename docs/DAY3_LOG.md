# Day 3 Log

Date: 2026-05-25

## Completed

### Tool binding layer (`src/agents/tool_binding.py`)
- `build_tools(allowed_root, kg_backend=None, code_timeout=10.0)` wraps the
  five Day-2 tool functions as langchain `@tool` instances.
- Environment-bound args (`allowed_root`, `kg_backend`) are closed over so the
  LLM-visible schema only exposes task-relevant fields. Example: the LLM sees
  `file_io_tool(action, path, content)`, not `allowed_root`.
- All wrappers catch `ToolError` and return it as `"ERROR: …"` text so the
  agent can read the failure and re-plan, instead of the run crashing.

### Arch-1: Single-LLM (`src/agents/single_llm.py`)
- `run_single_llm(task, llm, tools)` →
  1. `llm.bind_tools(tools).invoke([HumanMessage(task)])`
  2. If no `tool_calls`, return the first response as the final answer.
  3. Else execute every tool call, append each as a `ToolMessage`, invoke
     once more for a summary.
- One tool-selection pass + one summary pass. No `Thought/Action/Observation`
  loop — that's the deliberate Arch-1 baseline.
- Returns `SingleLLMResult(final_answer, tool_calls)`.

### Arch-2: ReAct (`src/agents/react.py`)
- `run_react(task, llm, tools, max_steps=10)` → `langgraph.prebuilt.create_react_agent`.
- `recursion_limit = max_steps * 2 + 5` so a budget of 10 reasoning steps
  leaves room for both AI and Tool messages plus the final response.
- Returns `ReActResult(final_answer, step_count)`.

### Test infra
- `tests/_stub_llm.py` defines `StubChatModel`: a minimal `BaseChatModel`
  that returns pre-canned `AIMessage` responses in order. `bind_tools` is a
  no-op — canned messages already encode any `tool_calls` we want to drive.
- Adopted because `langchain_core.language_models.fake_chat_models.FakeMessagesListChatModel`
  inherits the abstract `BaseChatModel.bind_tools` and raises `NotImplementedError`
  on `.bind_tools([])`.

## Verification

```bash
.venv/bin/python -m pytest -v
```

Result: **35 passed in 1.25s** (24 Day-2 + 2 Day-1 + 9 new):

| File | Tests |
|---|---|
| `test_tool_binding.py` | 5 |
| `test_single_llm.py` | 2 |
| `test_react.py` | 2 |

Smoke covered:
- 5 tools are exposed with the expected names and curried args.
- Calculator + file_io error-as-text path.
- Single-LLM: one tool call → summary; no tool call → first response.
- ReAct: one tool call → final; no tool call → immediate final.

## Open warnings

`langgraph.prebuilt.create_react_agent` raises a `LangGraphDeprecatedSinceV10`
warning. The replacement is `from langchain.agents import create_agent`, which
requires the `langchain` umbrella package — not currently installed (we only
have `langchain-core` and `langchain-openai`). Migration is deferred to Day 4
where Multi-Agent work will pull more agent-graph machinery and we can
re-evaluate dependencies in one pass.

## Still Not Verified

- Live LLM behavior — only the stub is exercised. A real OpenAI/Mixtral
  smoke test will run once `.env` is configured.
- Multi-tool plans — the stub returns only one tool call per turn.
- ReAct hitting `max_steps` — no test forces the loop to overflow yet.

## Next Step

Day 4: Arch-3 Multi-Agent (Planner / Worker / Critic) via LangGraph, and
re-examine whether to migrate to `langchain.agents.create_agent`.
