#!/usr/bin/env bash
set -euo pipefail

# Idempotent: re-running this on an existing checkout updates
# dependencies in place without destroying the venv.

PYTHON=${PYTHON:-python3}

if [ ! -d .venv ]; then
    echo "[setup] creating .venv with $PYTHON"
    "$PYTHON" -m venv .venv
else
    echo "[setup] reusing existing .venv"
fi

# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --upgrade pip
python -m pip install -r requirements.txt

mkdir -p data figures

echo
echo "[setup] running test suite as a smoke check"
python -m pytest -q

echo
echo "[setup] done. next steps:"
echo "  cp .env.example .env      # fill in OPENAI_API_KEY / OPENAI_BASE_URL"
echo "  python scripts/check_backends.py"
echo "  python scripts/run_sweep.py --backends stub --judge stub --db data/sweep.sqlite"
echo "  streamlit run src/dashboard/app.py"
