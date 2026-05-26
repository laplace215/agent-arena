# Day 1 Log

Date: 2026-05-25

## Completed

- Created the initial Python project skeleton.
- Added dependency list and setup script.
- Added `.env.example` for OpenAI-compatible proxy and local Mixtral backends.
- Added LLM backend config and factory.
- Added backend dry-run check script.
- Added Streamlit dashboard shell.
- Added initial backend unit tests.

## Verification

```bash
python3 -m py_compile src/llm/config.py src/llm/backend.py scripts/check_backends.py src/dashboard/app.py tests/test_llm_backend.py
```

Result: passed.

```bash
python3 scripts/check_backends.py --dry-run
```

Result: script runs and reports missing backend environment variables:

- `OPENAI_API_KEY`
- `OPENAI_BASE_URL`
- `MIXTRAL_API_KEY`
- `MIXTRAL_BASE_URL`

## Environment

- `.venv` created with `python3 -m venv .venv` (Python 3.13.13, miniconda host interpreter).
- Dependencies from `requirements.txt` installed into `.venv`.
- Conda envs `mixtral_tf436` and `slm_tog` were inspected and intentionally not reused: they hold the CoDe-KG Mixtral inference stack and do not contain langchain / langgraph / streamlit / chromadb. Mixtral is consumed over HTTP via `MIXTRAL_BASE_URL`, so agent-arena does not need torch/transformers and stays in its own venv.

## Verification

```bash
.venv/bin/python -m pytest -v
```

Result: 2 passed in 0.02s.

```bash
.venv/bin/streamlit run src/dashboard/app.py --server.port 8765 --server.headless true
curl --noproxy '*' http://127.0.0.1:8765/                   # HTTP 200, 5381 bytes
curl --noproxy '*' http://127.0.0.1:8765/_stcore/health     # ok
```

Note: `http_proxy` / `https_proxy` point at clash on `127.0.0.1:12345`, which 502s on direct localhost probes. Use `--noproxy '*'` when probing local servers.

## Still Not Verified

- Real OpenAI/Mixtral calls — pending backend credentials/endpoints.

## Next Step

Day 2: implement `web_search`, `code_exec`, `kg_retrieve`, `file_io`, `calculator` under `src/tools/` with unit tests.
