"""Calibration and cost-optimal thresholds.

If scores are calibrated (a score of 0.1 means a 10% fraud rate), decision
theory gives the cost-minimizing threshold directly: decline when
p * C_FN > (1 - p) * C_FP, i.e. p > C_FP / (C_FP + C_FN). With a missed fraud
costing $450 and a wrongful decline $30, that is 0.0625, far below the
default 0.5. A miscalibrated model breaks this rule, which is why calibration
is checked before the threshold is set.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass


def _logit(p: float) -> float:
    p = min(max(p, 1e-9), 1 - 1e-9)
    return math.log(p / (1 - p))


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def simulate_scores(
    n: int = 25_000, a: float = 0.4, b: float = 19.6, distortion: float = 1.5, seed: int = 11
) -> tuple[list[float], list[int]]:
    """Synthetic evaluation set with a MISCALIBRATED model.

    True risk p ~ Beta(a, b) (mean = a/(a+b) = 2%) and label ~ Bernoulli(p), so p
    itself is perfectly calibrated. The model reports sigmoid(distortion*logit(p) + 2):
    ranking is preserved (same AUC) but scores are inflated and overconfident,
    the typical result of training on a fraud-oversampled dataset."""
    rng = random.Random(seed)  # noqa: S311 - simulation, not crypto
    scores, labels = [], []
    for _ in range(n):
        p = rng.betavariate(a, b)
        labels.append(1 if rng.random() < p else 0)
        scores.append(_sigmoid(distortion * _logit(p) + 2.0))
    return scores, labels


def brier(scores: Sequence[float], labels: Sequence[int]) -> float:
    return sum((s - y) ** 2 for s, y in zip(scores, labels, strict=True)) / len(labels)


@dataclass(frozen=True)
class Bin:
    lo: float
    hi: float
    count: int
    mean_score: float
    fraud_rate: float


def reliability(scores: Sequence[float], labels: Sequence[int], bins: int = 10) -> list[Bin]:
    """Equal-count bins: each bin's mean score vs. its observed fraud rate."""
    pairs = sorted(zip(scores, labels, strict=True))
    size = math.ceil(len(pairs) / bins)
    out = []
    for i in range(0, len(pairs), size):
        chunk = pairs[i : i + size]
        out.append(
            Bin(
                chunk[0][0],
                chunk[-1][0],
                len(chunk),
                sum(s for s, _ in chunk) / len(chunk),
                sum(y for _, y in chunk) / len(chunk),
            )
        )
    return out


def ece(scores: Sequence[float], labels: Sequence[int], bins: int = 10) -> float:
    """Expected calibration error: count-weighted |mean score - fraud rate|."""
    n = len(labels)
    return sum(b.count / n * abs(b.mean_score - b.fraud_rate) for b in reliability(scores, labels, bins))


@dataclass(frozen=True)
class PlattScaler:
    a: float
    b: float

    def __call__(self, score: float) -> float:
        return _sigmoid(self.a * _logit(score) + self.b)


def fit_platt(scores: Sequence[float], labels: Sequence[int], iters: int = 50) -> PlattScaler:
    """Fit p = sigmoid(a*logit(s) + b) by Newton-Raphson on the log-loss.

    Two parameters, a convex objective and a closed-form 2x2 Hessian: no
    optimizer library needed. Fit it on held-out data, never the training set."""
    xs = [_logit(s) for s in scores]
    a, b = 1.0, 0.0
    for _ in range(iters):
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(xs, labels, strict=True):
            p = _sigmoid(a * x + b)
            w = p * (1 - p)
            ga += (p - y) * x
            gb += p - y
            haa += w * x * x
            hab += w * x
            hbb += w
        det = haa * hbb - hab * hab
        if det <= 0:
            break
        da = (hbb * ga - hab * gb) / det
        db = (haa * gb - hab * ga) / det
        a, b = a - da, b - db
        if abs(da) + abs(db) < 1e-9:
            break
    return PlattScaler(a, b)


def bayes_threshold(cost_fn: float, cost_fp: float) -> float:
    return cost_fp / (cost_fp + cost_fn)


def expected_cost(
    scores: Sequence[float], labels: Sequence[int], threshold: float, cost_fn: float, cost_fp: float
) -> float:
    cost = 0.0
    for s, y in zip(scores, labels, strict=True):
        if y and s < threshold:
            cost += cost_fn
        elif not y and s >= threshold:
            cost += cost_fp
    return cost


def best_threshold(
    scores: Sequence[float], labels: Sequence[int], cost_fn: float, cost_fp: float, steps: int = 200
) -> tuple[float, float]:
    """Empirical cost-minimizing threshold over a grid in [0, 1)."""
    grid = [i / steps for i in range(1, steps)]
    costs = [(expected_cost(scores, labels, t, cost_fn, cost_fp), t) for t in grid]
    c, t = min(costs)
    return t, c
