"""Wrongful-decline disparity by region for the challenger model."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class RegionRate:
    region: str
    legit: int
    wrongful: int
    rate: float
    ratio_to_best: float


def load_regions(path: Path) -> list[RegionRate]:
    with open(path, newline="") as f:
        raw = [
            (r["region"], int(r["legit_transactions"]), int(r["wrongful_declines"]))
            for r in csv.DictReader(f)
        ]
    best = min(w / n for _, n, w in raw)
    return [RegionRate(reg, n, w, w / n, (w / n) / best) for reg, n, w in raw]


def flagged(rates: list[RegionRate], max_ratio: float = 1.25) -> list[RegionRate]:
    return [r for r in rates if r.ratio_to_best > max_ratio]
