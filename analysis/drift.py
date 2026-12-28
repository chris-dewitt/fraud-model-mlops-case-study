"""Population Stability Index (PSI): how far a feature's distribution has moved.

PSI = sum over bins of (a_i - e_i) * ln(a_i / e_i), where e_i and a_i are the
shares of the reference ("expected") and current ("actual") samples in bin i.
Common reading: < 0.10 stable, 0.10-0.20 moderate shift, >= 0.20 investigate.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

EPS = 1e-4  # floor for empty bins so ln() stays finite


def quantile_edges(reference: Sequence[float], bins: int = 10) -> list[float]:
    """Interior bin edges at the reference sample's quantiles.

    Quantile bins give every bin ~equal reference mass, so PSI is not dominated
    by a few sparse tail bins the way fixed-width bins can be."""
    if bins < 2:
        raise ValueError("need at least 2 bins")
    s = sorted(reference)
    if not s:
        raise ValueError("reference sample is empty")
    edges = []
    for i in range(1, bins):
        pos = i * (len(s) - 1) / bins
        lo = math.floor(pos)
        hi = min(lo + 1, len(s) - 1)
        edges.append(s[lo] + (s[hi] - s[lo]) * (pos - lo))
    return sorted(set(edges))  # ties collapse duplicate edges


def bin_shares(sample: Sequence[float], edges: Sequence[float]) -> list[float]:
    counts = [0] * (len(edges) + 1)
    for x in sample:
        i = 0
        while i < len(edges) and x > edges[i]:
            i += 1
        counts[i] += 1
    n = len(sample)
    return [max(c / n, EPS) for c in counts]


def psi(reference: Sequence[float], current: Sequence[float], bins: int = 10) -> float:
    edges = quantile_edges(reference, bins)
    e = bin_shares(reference, edges)
    a = bin_shares(current, edges)
    return sum((ai - ei) * math.log(ai / ei) for ai, ei in zip(a, e, strict=False))
