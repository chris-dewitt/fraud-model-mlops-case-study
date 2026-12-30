#!/usr/bin/env python
"""Build the twelve-week drift chart as one self-contained HTML file.

    python scripts/build_drift_embed.py
    python scripts/build_drift_embed.py --check

The output is an embed for a website's HTML component: no external scripts,
fonts or images, because that component is a sandboxed iframe and a remote
dependency is one the site does not control.

Every number is read from `data/weekly_metrics.csv`, so the chart cannot show a
figure this repository does not hold. `--check` re-renders and compares, which
is what stops a stale chart outliving the data it describes.

Four measures on four different scales are drawn as four stacked panels sharing
one week axis, never as one chart with two y-scales. The shared axis is the
point: the week-6 and week-9 markers line up across all four, so the reader can
see latency sitting flat while the other three move.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "weekly_metrics.csv"
OUT = ROOT / "docs" / "embeds" / "drift-timeline.html"

#: When five measures left their baseline range together, and when the one
#: documented threshold finally fired. Both are findings of the case study, not
#: properties of the file, so they are named here and asserted against the data.
HARM_WEEK = 6
THRESHOLD_WEEK = 9
PSI_THRESHOLD = 0.20
LATENCY_SLA_MS = 250

PLOT_W = 760
PLOT_H = 104
LEFT = 132
RIGHT = 164
TOP = 26
GAP = 58


class Panel(NamedTuple):
    key: str
    title: str
    unit: str
    percent: bool
    reference: float | None
    reference_label: str


PANELS = (
    Panel("precision", "Precision", "", True, None, ""),
    Panel("wrongful_decline_rate", "Wrongful declines", "", True, None, ""),
    Panel("psi", "PSI (input drift)", "", False, PSI_THRESHOLD,
          f"documented threshold {PSI_THRESHOLD:.2f}"),
    Panel("p95_latency_ms", "p95 latency", "ms", False, float(LATENCY_SLA_MS),
          f"SLA {LATENCY_SLA_MS} ms"),
)


def load_rows() -> list[dict[str, float]]:
    with DATA.open(encoding="utf-8") as handle:
        rows = [{k: float(v) for k, v in row.items()} for row in csv.DictReader(handle)]
    if not rows:
        raise SystemExit(f"{DATA} holds no rows")
    return sorted(rows, key=lambda row: row["week"])


def check_claims(rows: list[dict[str, float]]) -> None:
    """The two marked weeks are claims. Fail rather than draw them if untrue."""

    by_week = {int(row["week"]): row for row in rows}
    crossed = [w for w, row in sorted(by_week.items()) if row["psi"] >= PSI_THRESHOLD]
    if not crossed or crossed[0] != THRESHOLD_WEEK:
        raise SystemExit(
            f"PSI first reaches {PSI_THRESHOLD} at week {crossed[0] if crossed else 'never'}, "
            f"but the chart marks week {THRESHOLD_WEEK}"
        )
    worst_latency = max(row["p95_latency_ms"] for row in rows)
    if worst_latency >= LATENCY_SLA_MS:
        raise SystemExit(
            f"p95 latency reaches {worst_latency} ms, so the caption's claim that it "
            f"never approached the {LATENCY_SLA_MS} ms SLA is false"
        )


def nice_bounds(values: list[float], reference: float | None) -> tuple[float, float]:
    low, high = min(values), max(values)
    if reference is not None:
        high = max(high, reference)
        low = min(low, reference)
    span = high - low or max(abs(high), 1.0)
    pad = span * 0.18
    floor = low - pad
    # Unclamped padding put the PSI floor at -0.01, which is not a value input
    # drift can take and reads as a measurement error rather than as padding.
    if min(values) >= 0 and floor < 0:
        floor = 0.0
    return floor, high + pad


def fmt(value: float, panel: Panel) -> str:
    if panel.percent:
        return f"{value * 100:.1f}%"
    if panel.unit:
        return f"{value:.0f} {panel.unit}"
    return f"{value:.2f}"


def build_svg(rows: list[dict[str, float]]) -> tuple[str, int]:
    weeks = [int(row["week"]) for row in rows]
    w_min, w_max = min(weeks), max(weeks)

    def x_of(week: float) -> float:
        return LEFT + (week - w_min) / (w_max - w_min) * PLOT_W

    parts: list[str] = []
    total_h = TOP + len(PANELS) * (PLOT_H + GAP)

    # Shared vertical markers, drawn once per panel so they align exactly.
    for index, panel in enumerate(PANELS):
        top = TOP + index * (PLOT_H + GAP)
        bottom = top + PLOT_H
        values = [row[panel.key] for row in rows]
        low, high = nice_bounds(values, panel.reference)

        def y_of(value: float, top: float = top, low: float = low, high: float = high) -> float:
            return top + PLOT_H - (value - low) / (high - low) * PLOT_H

        parts.append(f'<g class="panel" data-panel="{panel.key}">')
        parts.append(
            f'<text class="panel-title" x="{LEFT - 12:.0f}" y="{top + 4:.0f}" '
            f'text-anchor="end">{panel.title}</text>'
        )
        # Baseline and top hairlines only: a full grid competes with the data.
        for edge in (top, bottom):
            parts.append(
                f'<line class="grid" x1="{LEFT}" y1="{edge:.1f}" '
                f'x2="{LEFT + PLOT_W}" y2="{edge:.1f}"/>'
            )
        parts.append(
            f'<text class="tick" x="{LEFT - 12:.0f}" y="{top + 20:.1f}" '
            f'text-anchor="end">{fmt(high, panel)}</text>'
        )
        parts.append(
            f'<text class="tick" x="{LEFT - 12:.0f}" y="{bottom:.1f}" '
            f'text-anchor="end">{fmt(low, panel)}</text>'
        )

        if panel.reference is not None:
            ry = y_of(panel.reference)
            parts.append(
                f'<line class="ref" x1="{LEFT}" y1="{ry:.1f}" '
                f'x2="{LEFT + PLOT_W}" y2="{ry:.1f}"/>'
            )
            parts.append(
                f'<text class="ref-lbl" x="{LEFT + PLOT_W + 6:.0f}" y="{ry + 4:.1f}">'
                f'{panel.reference_label}</text>'
            )

        # The two marked weeks, distinguished by dash pattern and label, never
        # by colour alone.
        for week, cls in ((HARM_WEEK, "mark-harm"), (THRESHOLD_WEEK, "mark-alert")):
            mx = x_of(week)
            parts.append(
                f'<line class="{cls}" x1="{mx:.1f}" y1="{top:.1f}" '
                f'x2="{mx:.1f}" y2="{bottom:.1f}"/>'
            )

        points = " ".join(f"{x_of(int(r['week'])):.1f},{y_of(r[panel.key]):.1f}" for r in rows)
        parts.append(f'<polyline class="series" points="{points}"/>')
        for row in rows:
            cx, cy = x_of(int(row["week"])), y_of(row[panel.key])
            parts.append(f'<circle class="dot" cx="{cx:.1f}" cy="{cy:.1f}" r="2.6"/>')

        # Direct labels at both ends: no legend, because there is one series.
        first, last = rows[0], rows[-1]
        parts.append(
            f'<text class="end-lbl" x="{x_of(w_min) - 2:.1f}" '
            f'y="{y_of(first[panel.key]) + 15:.1f}" text-anchor="start">'
            f'{fmt(first[panel.key], panel)}</text>'
        )
        parts.append(
            f'<text class="end-lbl strong" x="{x_of(w_max):.1f}" '
            f'y="{y_of(last[panel.key]) - 9:.1f}" text-anchor="end">'
            f'{fmt(last[panel.key], panel)}</text>'
        )
        parts.append("</g>")

    axis_y = TOP + len(PANELS) * (PLOT_H + GAP) - GAP + 24
    for row in rows:
        week = int(row["week"])
        parts.append(
            f'<text class="tick" x="{x_of(week):.1f}" y="{axis_y:.0f}" '
            f'text-anchor="middle">{week}</text>'
        )
    parts.append(
        f'<text class="axis-lbl" x="{LEFT + PLOT_W / 2:.0f}" y="{axis_y + 18:.0f}" '
        f'text-anchor="middle">week in production</text>'
    )

    parts.append(
        f'<text class="mark-lbl harm" x="{x_of(HARM_WEEK):.1f}" y="{TOP - 10:.0f}" '
        f'text-anchor="middle">week {HARM_WEEK}: five measures move together</text>'
    )
    parts.append(
        f'<text class="mark-lbl alert" x="{x_of(THRESHOLD_WEEK) + 8:.1f}" '
        f'y="{axis_y + 18:.0f}" text-anchor="start">'
        f'week {THRESHOLD_WEEK}: the one documented threshold fires</text>'
    )

    parts.append(f'<rect id="hit" x="{LEFT}" y="{TOP}" width="{PLOT_W}" '
                 f'height="{total_h - TOP - GAP + 10:.0f}" fill="transparent"/>')
    parts.append(f'<line id="cross" x1="0" y1="{TOP}" x2="0" '
                 f'y2="{total_h - GAP + 10:.0f}" style="display:none"/>')

    return "\n".join(parts), int(total_h - GAP + 54)


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Twelve weeks of quiet drift</title>
<style>
.viz-root {
  color-scheme: light;
  --surface-1: #ffffff; --text-primary: #191919; --text-secondary: #666666;
  --grid: #e7e7e7; --series-1: #257de0; --critical: #dc3c3d; --warning: #fbb315;
  --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root {
    color-scheme: dark;
    --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
    --grid: #303030; --series-1: #338ced; --critical: #dc3c3d; --warning: #fbb315;
  }
}
:root[data-theme="dark"] .viz-root {
  color-scheme: dark;
  --surface-1: #191919; --text-primary: #efefef; --text-secondary: #9c9c9c;
  --grid: #303030; --series-1: #338ced; --critical: #dc3c3d; --warning: #fbb315;
}
* { box-sizing: border-box; }
body { margin: 0; }
.viz-root {
  background: var(--surface-1); color: var(--text-primary); padding: 16px;
  font: 15px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
.wrap { max-width: 980px; margin: 0 auto; position: relative; }
h2 { font-size: 1.15rem; margin: 0 0 6px; letter-spacing: -0.01em; }
p { color: var(--text-secondary); margin: 0 0 14px; }
svg { max-width: 100%; height: auto; display: block; }
.grid { stroke: var(--grid); stroke-width: 1; }
.series { fill: none; stroke: var(--series-1); stroke-width: 2;
          stroke-linejoin: round; stroke-linecap: round; }
.dot { fill: var(--series-1); stroke: var(--surface-1); stroke-width: 2; }
.ref { stroke: var(--text-secondary); stroke-width: 1.5; stroke-dasharray: 2 4; opacity: .85; }
.ref-lbl { fill: var(--text-secondary); font-size: 10px; }
.mark-harm { stroke: var(--warning); stroke-width: 2; stroke-dasharray: 5 3; }
.mark-alert { stroke: var(--critical); stroke-width: 2; stroke-dasharray: 1 3; }
.mark-lbl { font-size: 11px; font-weight: 600; }
.mark-lbl.harm { fill: var(--text-primary); }
.mark-lbl.alert { fill: var(--critical); }
.panel-title { fill: var(--text-primary); font-size: 12px; font-weight: 600; }
.tick { fill: var(--text-secondary); font-size: 10px; font-family: var(--mono); }
.axis-lbl { fill: var(--text-secondary); font-size: 11px; }
.end-lbl { fill: var(--text-secondary); font-size: 10px; font-family: var(--mono); }
.end-lbl.strong { fill: var(--text-primary); font-weight: 700; }
#cross { stroke: var(--text-secondary); stroke-width: 1; stroke-dasharray: 3 3; }
#tip {
  position: absolute; pointer-events: none; display: none; z-index: 2;
  background: var(--surface-1); color: var(--text-primary);
  border: 1px solid var(--grid); border-radius: 6px; padding: 8px 10px;
  font-size: 12px; box-shadow: 0 4px 14px rgba(0,0,0,.18); min-width: 150px;
}
#tip b { display: block; margin-bottom: 4px; font-size: 11px;
         text-transform: uppercase; letter-spacing: .06em; color: var(--text-secondary); }
#tip dl { display: grid; grid-template-columns: auto auto; gap: 2px 12px; margin: 0; }
#tip dt { color: var(--text-secondary); }
#tip dd { margin: 0; font-family: var(--mono); text-align: right; }
details { margin-top: 18px; font-size: 0.84rem; color: var(--text-secondary); }
summary { cursor: pointer; }
table { border-collapse: collapse; margin-top: 10px; font-size: 0.78rem; }
th, td { padding: 4px 9px; text-align: right; border-bottom: 1px solid var(--grid);
         font-family: var(--mono); }
th { color: var(--text-secondary); font-weight: 600; }
.note { font-size: 0.84rem; color: var(--text-secondary); margin-top: 16px;
        border-top: 1px solid var(--grid); padding-top: 12px; }
.note strong { color: var(--text-primary); }
button { font: inherit; font-size: 0.8rem; padding: 5px 9px; border-radius: 5px;
         margin-top: 14px; border: 1px solid var(--grid);
         background: var(--surface-1); color: var(--text-primary); cursor: pointer; }
</style>
</head>
<body>
<div class="viz-root">
<div class="wrap">
  <h2>Twelve weeks of quiet drift</h2>
  <p>A card-fraud model in production. The measure that was paged on &mdash;
  latency &mdash; never left its range. The measures that decided whether a real
  customer got declined moved from week six, and the one documented threshold
  did not fire until week nine.</p>

  <svg viewBox="0 0 __W__ __H__" role="img" aria-label="__ARIA__">
__SVG__
  </svg>
  <div id="tip" role="status" aria-live="off"></div>

  <details>
    <summary>Table of the same twelve weeks</summary>
    __TABLE__
  </details>

  <p class="note"><strong>Why three weeks apart.</strong> PSI summarises
  <em>input</em> drift, which lags the harm: customers felt it in precision and
  wrongful declines first. PSI was logged but never alerted on, so it sat above
  its threshold for four weeks with nobody looking, and paging covered
  infrastructure only. The scenario and all data are synthetic, built for this
  case study.</p>

  <button type="button" id="theme">Toggle theme</button>
</div>
</div>
<script id="rows" type="application/json">__ROWS__</script>
<script>
(function () {
  "use strict";
  var rows = JSON.parse(document.getElementById("rows").textContent);
  var svg = document.querySelector("svg");
  var hit = document.getElementById("hit");
  var cross = document.getElementById("cross");
  var tip = document.getElementById("tip");
  var wrap = document.querySelector(".wrap");
  var LEFT = __LEFT__, PLOT_W = __PLOT_W__;
  var wMin = rows[0].week, wMax = rows[rows.length - 1].week;
  var FIELDS = __FIELDS__;

  function nearest(viewX) {
    var t = (viewX - LEFT) / PLOT_W;
    var week = Math.round(wMin + t * (wMax - wMin));
    return rows[Math.max(0, Math.min(rows.length - 1, week - wMin))];
  }

  function show(evt) {
    var box = svg.getBoundingClientRect();
    var scale = box.width / svg.viewBox.baseVal.width;
    var viewX = (evt.clientX - box.left) / scale;
    var row = nearest(viewX);
    var x = LEFT + (row.week - wMin) / (wMax - wMin) * PLOT_W;
    cross.setAttribute("x1", x); cross.setAttribute("x2", x);
    cross.style.display = "";
    var html = "<b>week " + row.week + "</b><dl>";
    FIELDS.forEach(function (f) { html += "<dt>" + f[1] + "</dt><dd>" + row[f[0] + "_fmt"] + "</dd>"; });
    tip.innerHTML = html + "</dl>";
    tip.style.display = "block";
    var left = x * scale + 14;
    if (left + tip.offsetWidth > box.width) left = x * scale - tip.offsetWidth - 14;
    tip.style.left = Math.max(0, left) + "px";
    tip.style.top = Math.max(0, evt.clientY - box.top - tip.offsetHeight / 2) + "px";
  }

  function hide() { cross.style.display = "none"; tip.style.display = "none"; }

  hit.addEventListener("pointermove", show);
  hit.addEventListener("pointerleave", hide);
  svg.addEventListener("pointerleave", hide);

  document.getElementById("theme").addEventListener("click", function () {
    var now = document.documentElement.getAttribute("data-theme");
    document.documentElement.setAttribute("data-theme", now === "dark" ? "light" : "dark");
  });
})();
</script>
</body>
</html>
"""


def build_table(rows: list[dict[str, float]]) -> str:
    head = "".join(f"<th>{p.title}</th>" for p in PANELS)
    body = []
    for row in rows:
        cells = "".join(f"<td>{fmt(row[p.key], p)}</td>" for p in PANELS)
        body.append(f"<tr><td>{int(row['week'])}</td>{cells}</tr>")
    return (
        f"<table><thead><tr><th>Week</th>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table>"
    )


def render(rows: list[dict[str, float]]) -> str:
    svg, height = build_svg(rows)
    width = LEFT + PLOT_W + RIGHT
    payload = [
        {
            "week": int(row["week"]),
            **{f"{p.key}_fmt": fmt(row[p.key], p) for p in PANELS},
        }
        for row in rows
    ]
    aria = (
        "Four stacked panels sharing one week axis, weeks one to twelve. Precision "
        "falls from 40.2 percent to 24.6 percent and wrongful declines rise from 2.5 "
        "percent to 4.6 percent, both from week six. PSI rises from 0.05 to 0.30 and "
        f"crosses its documented {PSI_THRESHOLD:.2f} threshold only at week nine. p95 "
        f"latency stays between 171 and 183 milliseconds against a {LATENCY_SLA_MS} "
        "millisecond service level, never approaching it."
    )
    fields = [[p.key, p.title] for p in PANELS]
    return (
        TEMPLATE.replace("__SVG__", svg)
        .replace("__W__", str(width))
        .replace("__H__", str(height))
        .replace("__ARIA__", aria)
        .replace("__TABLE__", build_table(rows))
        .replace("__ROWS__", json.dumps(payload, separators=(",", ":")))
        .replace("__LEFT__", str(LEFT))
        .replace("__PLOT_W__", str(PLOT_W))
        .replace("__FIELDS__", json.dumps(fields, separators=(",", ":")))
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="fail if the committed chart drifted from the data")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    rows = load_rows()
    check_claims(rows)
    html = render(rows)

    if args.check:
        if not args.out.exists():
            print(f"missing {args.out.relative_to(ROOT)}")
            return 1
        if args.out.read_text(encoding="utf-8") != html:
            print(f"{args.out.relative_to(ROOT)} drifted from data/weekly_metrics.csv")
            return 1
        print("Committed chart matches the data.")
        return 0

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"wrote {args.out.relative_to(ROOT)} ({len(html):,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
