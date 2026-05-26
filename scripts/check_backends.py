#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.llm import build_llm, get_backend_config  # noqa: E402


def check_backend(name: str, dry_run: bool) -> bool:
    config = get_backend_config(name)  # type: ignore[arg-type]
    missing = config.missing_env()
    if missing:
        print(f"[{name}] missing env: {', '.join(missing)}")
        return False

    print(f"[{name}] configured: model={config.model}, base_url={config.base_url}")
    if dry_run:
        return True

    llm = build_llm(name, max_tokens=16)  # type: ignore[arg-type]
    response = llm.invoke("Reply with exactly: hi")
    print(f"[{name}] response: {response.content}")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Agent Arena LLM backends.")
    parser.add_argument("--backend", choices=["openai", "mixtral", "all"], default="all")
    parser.add_argument("--dry-run", action="store_true", help="Validate config without API calls.")
    args = parser.parse_args()

    names = ["openai", "mixtral"] if args.backend == "all" else [args.backend]
    ok = True
    for name in names:
        ok = check_backend(name, args.dry_run) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
