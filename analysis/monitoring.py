"""Read the weekly production series and find when the model went wrong."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

# Metric -> direction that means "worse".
WATCHED = {
    "recall": "down",
    "precision": "down",
    "wrongful_decline_rate": "up",
    "alert_rate": "up",
    "psi": "up",
}


@dataclass(frozen=True)
class Diagnosis:
    baseline_weeks: int
    baseline: dict[str, tuple[float, float, float]]  # metric -> (mean, min, max)
    earliest_review_week: int | None
    breaches_at_earliest: list[str]
    psi_threshold: float
    psi_threshold_week: int | None
    psi_weeks_above: int


def load_weekly(path: Path) -> list[dict[str, float]]:
    with open(path, newline="") as f:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(f)]


def diagnose(rows: list[dict[str, float]], baseline_weeks: int = 5,
             min_breaches: int = 2, psi_threshold: float = 0.20) -> Diagnosis:
    """Earliest review signal = first week where at least `min_breaches`
    watched metrics leave their baseline min/max range in the bad direction.
    Separately, report the first week PSI reaches the documented threshold."""
    base = rows[:baseline_weeks]
    baseline = {}
    for m in WATCHED:
        vals = [r[m] for r in base]
        baseline[m] = (sum(vals) / len(vals), min(vals), max(vals))

    earliest, breaches_at = None, []
    for r in rows[baseline_weeks:]:
        breaches = [
            m for m, d in WATCHED.items()
            if (d == "up" and r[m] > baseline[m][2]) or (d == "down" and r[m] < baseline[m][1])
        ]
        if len(breaches) >= min_breaches:
            earliest, breaches_at = int(r["week"]), breaches
            break

    above = [int(r["week"]) for r in rows if r["psi"] >= psi_threshold]
    return Diagnosis(
        baseline_weeks=baseline_weeks,
        baseline=baseline,
        earliest_review_week=earliest,
        breaches_at_earliest=breaches_at,
        psi_threshold=psi_threshold,
        psi_threshold_week=above[0] if above else None,
        psi_weeks_above=len(above),
    )


def excess_wrongful_declines(rows: list[dict[str, float]], baseline_rate: float,
                             from_week: int, prevalence: float = 0.02) -> int:
    """Legitimate customers declined above the baseline rate since `from_week`."""
    total = 0.0
    for r in rows:
        if r["week"] >= from_week:
            legit = r["transactions"] * (1 - prevalence)
            total += legit * (r["wrongful_decline_rate"] - baseline_rate)
    return round(total)
