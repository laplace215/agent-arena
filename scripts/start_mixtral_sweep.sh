#!/usr/bin/env bash
# One-shot Mixtral sweep: starts vllm Mixtral OpenAI server on :8000,
# waits for it to be ready, then runs the 150-run Mixtral sweep with
# Mixtral itself as the judge (fully offline — but web_search_tool
# still needs SSH reverse-tunnel for HotpotQA IR/MH tasks).
#
# Both vllm server and the sweep are launched with nohup + setsid so
# they survive SSH disconnects. Logs:
#   data/vllm.log
#   data/sweep_mixtral.log
#
# PID files:
#   data/vllm.pid
#   data/sweep.pid

set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

VLLM_BIN=/data/wyx13582305071/miniconda3/envs/vllm_serve/bin/vllm
# Mistral-7B-Instruct-v0.3 over Mixtral 8x7B because:
#   1. Mixtral is a base model (no instruct tuning) — bad for tool calling
#   2. Mixtral lacks tokenizer.model.v* / tekken.json that vllm 0.6.6
#      --tokenizer-mode mistral needs for the mistral tool parser
#   3. Mistral 7B Instruct v0.3 ships tokenizer.model.v3 + IS instruct-tuned
# Stored backend name stays "mixtral" in SQLite (driven by .env).
# FINDINGS.md notes the actual model.
MODEL_PATH=/data/wyx13582305071/models/mistral-7b-instruct-v0.3
VENV_PYTHON="$ROOT/.venv/bin/python"

mkdir -p data

# ---------- 1. start vllm Mixtral server ---------------------------------

if pgrep -af "vllm serve" >/dev/null; then
    echo "[vllm] already running (PID $(pgrep -f 'vllm serve' | head -1))"
else
    # Mistral-7B-Instruct-v0.3 fp16 ≈ 14GB. Single L20 has 30GB+ headroom
    # for KV cache at max_model_len=8192. Pin to GPU 1 because GPU 0 is
    # shared with another user's training job.
    # --tokenizer-mode mistral picks up tokenizer.model.v3, which lets
    # --tool-call-parser mistral actually parse tool output. With the
    # default 'auto' mode vllm logs "Non-Mistral tokenizer detected" and
    # returns 500 on every tool-using chat completion.
    echo "[vllm] starting on :8000 (Mistral-7B-Instruct-v0.3 on GPU 1)"
    nohup setsid env CUDA_VISIBLE_DEVICES=1 \
        "$VLLM_BIN" serve "$MODEL_PATH" \
        --port 8000 --host 127.0.0.1 \
        --tensor-parallel-size 1 --dtype float16 \
        --max-model-len 8192 --served-model-name mistral-7b-instruct-v0.3 \
        --tokenizer-mode mistral \
        --enable-auto-tool-choice --tool-call-parser mistral \
        > data/vllm.log 2>&1 < /dev/null &
    sleep 5
    VLLM_PID=$(pgrep -f "vllm serve" | head -1)
    echo "$VLLM_PID" > data/vllm.pid
    echo "[vllm] PID $VLLM_PID — see data/vllm.log"
fi

# ---------- 2. wait for vllm to be ready ---------------------------------

echo "[vllm] waiting for Mixtral to load (Mixtral fp16 = ~5-6 min)..."
DEADLINE=$(($(date +%s) + 900))   # 15 min timeout
while [[ $(date +%s) -lt $DEADLINE ]]; do
    if curl --noproxy '*' -sS --max-time 3 http://127.0.0.1:8000/v1/models 2>/dev/null | grep -q '"id"'; then
        echo "[vllm] ✓ ready"
        break
    fi
    sleep 10
done
if ! curl --noproxy '*' -sS --max-time 3 http://127.0.0.1:8000/v1/models 2>/dev/null | grep -q '"id"'; then
    echo "[vllm] ✗ never came up — check data/vllm.log"
    exit 1
fi

# ---------- 3. start sweep (detached) ------------------------------------

# .env supplies OPENAI_API_KEY / OPENAI_BASE_URL (for the previous
# OpenAI runs in the same SQLite); the sweep uses MIXTRAL_* for the
# new runs.
set -a; source .env; set +a

if pgrep -af "scripts/run_sweep.py.*mixtral" >/dev/null; then
    echo "[sweep] already running"
    exit 0
fi

echo "[sweep] kicking off Mixtral sweep (150 runs, ~1.5-2h)"
# NO_PROXY: bypass clash SOCKS for localhost — without this httpx
# routes 127.0.0.1:8000 through the proxy and gets 502 from clash.
nohup setsid env NO_PROXY="127.0.0.1,localhost" no_proxy="127.0.0.1,localhost" \
    "$VENV_PYTHON" -u scripts/run_sweep.py \
    --backends mixtral \
    --architectures single_llm react multi_agent \
    --judge mixtral \
    --db data/sweep.sqlite \
    --retries 5 \
    > data/sweep_mixtral.log 2>&1 < /dev/null &
sleep 3
SWEEP_PID=$(pgrep -f "scripts/run_sweep.py.*mixtral" | head -1)
echo "$SWEEP_PID" > data/sweep.pid
echo "[sweep] PID $SWEEP_PID — tail data/sweep_mixtral.log to watch"
echo ""
echo "Done.  When the sweep is finished (look for 'Acceptance:' line),"
echo "run scripts/analyze_findings.py to refresh the FINDINGS tables."
