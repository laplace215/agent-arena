#!/usr/bin/env python3
"""Validate tasks/tasks.jsonl against the Day-6 schema and distribution."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.eval import validate_file  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path, nargs="?", default=ROOT / "tasks" / "tasks.jsonl")
    args = parser.parse_args()

    errors = validate_file(args.path)
    if errors:
        print(f"{args.path}: {len(errors)} validation errors")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(f"{args.path}: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
