# Site embeds

Self-contained HTML for a website's HTML component. Generated from this
repository's own data, never hand-edited.

| Embed | Generator | Drift check |
|---|---|---|
| `drift-timeline.html` | `scripts/build_drift_embed.py` | `--check` |

```bash
python scripts/build_drift_embed.py          # regenerate
python scripts/build_drift_embed.py --check  # fail if it drifted from the data
```

## What these are built to

- **No network.** No external scripts, stylesheets, fonts or images. The host
  component is a sandboxed iframe, and a remote dependency is one the site does
  not control.
- **Generated, not written.** Every figure comes from `data/weekly_metrics.csv`.
  A hand-written chart drifts from the data the moment either changes, and the
  drift is invisible: the page still renders, it just stops being true.
- **The claims are asserted, not trusted.** `check_claims` fails the build if
  PSI does not first cross its threshold in the week the chart marks, or if p95
  latency ever reaches the SLA the caption says it never approached. A caption
  that can go stale silently is worse than no caption.
- **Four scales, four panels.** Precision, wrongful declines, PSI and latency
  are drawn as stacked panels sharing one week axis, never as one chart with two
  y-scales. The shared axis is the argument: the week-6 and week-9 markers line
  up, so a reader can see latency flat while the other three move.
- **Identity is never colour alone.** The two marked weeks differ by dash
  pattern and carry text labels; each panel has one series and direct end
  labels rather than a legend.
- **A table view** of the same twelve weeks sits under the chart for anyone who
  cannot read the plot.

## Putting one on a site

Regenerate, run `--check`, copy the whole file into the HTML component, and set
its height to about 900px desktop / 1200px mobile. The component does not
re-render when this repository changes: a changed CSV means repeating the paste.
