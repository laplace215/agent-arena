#!/usr/bin/env python3
"""Headless screenshot the running dashboard.

Assumes `streamlit run src/dashboard/app.py --server.port 8765` is
already up. Captures both:
  - figures/dashboard.png  (Cross-Run Comparison tab — the headline)
  - figures/dashboard_browser.png  (Run Browser tab — for FINDINGS context)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "figures"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8765")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--wait", type=int, default=4000,
                        help="ms to wait for charts to fully render")
    args = parser.parse_args()

    FIGURES.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            ctx = browser.new_context(viewport={"width": args.width,
                                                 "height": args.height})
            page = ctx.new_page()

            print(f"[shot] loading {args.url}")
            page.goto(args.url, wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(args.wait)

            # Tab 3 — Cross-Run Comparison
            print("[shot] clicking Cross-Run Comparison tab")
            page.get_by_role("tab", name="Cross-Run Comparison").click()
            page.wait_for_timeout(args.wait)
            out = FIGURES / "dashboard.png"
            page.screenshot(path=str(out), full_page=True)
            print(f"[shot] wrote {out}")

            # Tab 1 — Run Browser (bonus, for context)
            print("[shot] clicking Run Browser tab")
            page.get_by_role("tab", name="Run Browser").click()
            page.wait_for_timeout(2000)
            out2 = FIGURES / "dashboard_browser.png"
            page.screenshot(path=str(out2), full_page=True)
            print(f"[shot] wrote {out2}")
        finally:
            browser.close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
