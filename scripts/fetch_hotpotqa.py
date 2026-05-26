#!/usr/bin/env python3
"""Pull a small validation subset of HotpotQA via the HuggingFace
datasets-server (no `datasets` package required, no auth).

Writes filtered samples to tasks/_hotpotqa_subset.jsonl. Filter rules:
- answer is non-empty and ≤ 4 whitespace tokens (so ``contains`` scoring
  is reliable),
- answer is not just "yes" / "no" (those are too easy to game),
- de-duplicated by question text.

Re-run is idempotent — overwrites the file.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tasks" / "_hotpotqa_subset.jsonl"
URL = (
    "https://datasets-server.huggingface.co/rows"
    "?dataset=hotpotqa/hotpot_qa&config=distractor&split=validation"
    "&offset={offset}&length={length}"
)


def fetch_page(offset: int, length: int) -> list[dict]:
    url = URL.format(offset=offset, length=length)
    req = urllib.request.Request(url, headers={"User-Agent": "agent-arena/0.1"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read())
    return [row["row"] for row in data.get("rows", [])]


def keep(row: dict) -> bool:
    ans = (row.get("answer") or "").strip()
    if not ans:
        return False
    if ans.lower() in {"yes", "no"}:
        return False
    if len(ans.split()) > 4:
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", type=int, default=30,
                        help="Number of usable samples to retain.")
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--page-size", type=int, default=20)
    args = parser.parse_args()

    seen_q: set[str] = set()
    kept: list[dict] = []
    offset = 0
    for _ in range(args.max_pages):
        try:
            rows = fetch_page(offset, args.page_size)
        except urllib.error.URLError as exc:
            print(f"[fetch] {exc} at offset={offset}", file=sys.stderr)
            return 1
        if not rows:
            break
        for row in rows:
            q = (row.get("question") or "").strip()
            if not q or q in seen_q:
                continue
            if not keep(row):
                continue
            seen_q.add(q)
            kept.append({
                "id": row["id"],
                "question": q,
                "answer": row["answer"].strip(),
                "type": row.get("type", ""),
                "level": row.get("level", ""),
            })
            if len(kept) >= args.target:
                break
        if len(kept) >= args.target:
            break
        offset += args.page_size
        time.sleep(0.2)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for item in kept:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"Wrote {len(kept)} samples to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
