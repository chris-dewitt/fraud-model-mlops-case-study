"""Statistical power and sample size for comparing two recall rates.

Answers the governance question "how long must a shadow test run before its
result means anything?" Fraud is rare, so the binding constraint is the number
of FRAUD cases, not transactions.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from statistics import NormalDist

Z = NormalDist()


def n_per_arm(p1: float, p2: float, alpha: float = 0.05, power: float = 0.80) -> int:
    """Fraud cases needed per arm to detect p1 -> p2 with a two-sided z-test.

    n = [z_{1-a/2} sqrt(2 pbar qbar) + z_{1-b} sqrt(p1 q1 + p2 q2)]^2 / (p2 - p1)^2
    (Fleiss, Statistical Methods for Rates and Proportions)."""
    if p1 == p2:
        raise ValueError("effect size is zero")
    pbar = (p1 + p2) / 2
    za, zb = Z.inv_cdf(1 - alpha / 2), Z.inv_cdf(power)
    num = za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil(num**2 / (p2 - p1) ** 2)


def achieved_power(p1: float, p2: float, n: int, alpha: float = 0.05) -> float:
    """Power of the two-sided test with n cases per arm (inverse of n_per_arm)."""
    pbar = (p1 + p2) / 2
    se0 = math.sqrt(2 * pbar * (1 - pbar) / n)
    se1 = math.sqrt((p1 * (1 - p1) + p2 * (1 - p2)) / n)
    za = Z.inv_cdf(1 - alpha / 2)
    return Z.cdf((abs(p2 - p1) - za * se0) / se1)


def mde(p1: float, n: int, alpha: float = 0.05, power: float = 0.80) -> float:
    """Minimum detectable improvement over p1 with n cases per arm (bisection)."""
    lo, hi = 1e-6, 1 - p1 - 1e-6
    for _ in range(60):
        mid = (lo + hi) / 2
        if achieved_power(p1, p1 + mid, n, alpha) < power:
            lo = mid
        else:
            hi = mid
    return hi


@dataclass(frozen=True)
class BootstrapCI:
    estimate: float
    low: float
    high: float
    reps: int


def paired_bootstrap_recall_diff(
    both: int, a_only: int, b_only: int, neither: int, reps: int = 10_000, seed: int = 7
) -> BootstrapCI:
    """Percentile CI for recall(B) - recall(A) on the SAME fraud cases.

    Resampling whole cases keeps each case's paired outcome together, so the CI
    reflects the correlation between models that an unpaired test ignores.
    Only the discordant cells move the difference: diff = (b_only - a_only) / n."""
    n = both + a_only + b_only + neither
    cells = [0] * both + [-1] * a_only + [1] * b_only + [0] * neither
    rng = random.Random(seed)  # noqa: S311 - statistical resampling, not crypto
    diffs = sorted(sum(rng.choices(cells, k=n)) / n for _ in range(reps))
    return BootstrapCI(
        estimate=(b_only - a_only) / n,
        low=diffs[int(0.025 * reps)],
        high=diffs[int(0.975 * reps) - 1],
        reps=reps,
    )
