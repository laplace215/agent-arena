# figures

Screenshots and exported charts for the project README and FINDINGS.md.

## Expected files

| File | What | When to capture |
|---|---|---|
| `dashboard.png` | Full Streamlit dashboard, Cross-Run Comparison tab | After the first real-backend sweep populates `data/sweep.sqlite` |
| `heatmap.png` (optional) | Heatmap only, cropped | If the full dashboard is too tall for README |
| `pareto.png` (optional) | Pareto scatter only | Same |
| `failure_modes.png` (optional) | Failure-mode stacked bar only | Same |

## How to capture

```bash
# Terminal A
streamlit run src/dashboard/app.py --server.port 8765

# Terminal B — pick one
# macOS: Cmd-Shift-4, drag over browser
# Linux: gnome-screenshot -a
# headless: install playwright or chromium-headless, screenshot
#          http://localhost:8765/?... (Streamlit URL-state lets you
#          pre-select the Comparison tab via the embed query string)
```

Save to this directory; commit the PNG; the existing `![dashboard]`
reference in the project README will start rendering.

## Gitignore note

`.gitignore` excludes `figures/*.png` and `figures/*.svg` by default
to avoid checking in stale screenshots during iteration. **For the
final README screenshot, force-add it**:

```bash
git add -f figures/dashboard.png
```
