"""Champion vs. challenger evaluation: metrics, significance, cost, latency."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ArmResult:
    name: str
    tp: int
    fp: int
    n_fraud: int
    n_legit: int
    p95_ms: float

    @property
    def fn(self) -> int:
        return self.n_fraud - self.tp

    @property
    def recall(self) -> float:
        return self.tp / self.n_fraud

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp)

    @property
    def wrongful_decline_rate(self) -> float:
        return self.fp / self.n_legit

    def net_cost(self, cost_fn: float, cost_fp: float) -> float:
        return self.fn * cost_fn + self.fp * cost_fp


@dataclass(frozen=True)
class TwoProportionTest:
    diff: float
    z: float
    p_value: float
    ci_low: float
    ci_high: float


def _normal_sf(z: float) -> float:
    """Upper-tail probability of the standard normal."""
    return 0.5 * math.erfc(z / math.sqrt(2))


def two_proportion_test(x1: int, n1: int, x2: int, n2: int, z_crit: float = 1.96) -> TwoProportionTest:
    """Two-sided z-test for p2 - p1 (pooled SE) with an unpooled Wald CI."""
    p1, p2 = x1 / n1, x2 / n2
    pooled = (x1 + x2) / (n1 + n2)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n1 + 1 / n2))
    z = (p2 - p1) / se_pooled
    se_unpooled = math.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    diff = p2 - p1
    return TwoProportionTest(
        diff=diff,
        z=z,
        p_value=2 * _normal_sf(abs(z)),
        ci_low=diff - z_crit * se_unpooled,
        ci_high=diff + z_crit * se_unpooled,
    )


def load_arms(cfg: dict) -> dict[str, ArmResult]:
    n_fraud = cfg["n_fraud"]
    n_legit = cfg["n_transactions"] - n_fraud
    return {
        name: ArmResult(name, a["tp"], a["fp"], n_fraud, n_legit, a["p95_ms"])
        for name, a in cfg["arms"].items()
    }


@dataclass(frozen=True)
class McNemarResult:
    b: int  # champion caught, challenger missed
    c: int  # challenger caught, champion missed
    chi2: float
    p_value: float


def mcnemar_test(b: int, c: int) -> McNemarResult:
    """McNemar's test with continuity correction for paired outcomes.

    When both models score the SAME transactions, only the discordant pairs
    (b, c) carry information about which model is better. chi2 has 1 degree of
    freedom, so p = P(Z^2 > chi2) = 2 * P(Z > sqrt(chi2))."""
    if b + c == 0:
        return McNemarResult(b, c, 0.0, 1.0)
    chi2 = (abs(b - c) - 1) ** 2 / (b + c)
    return McNemarResult(b, c, chi2, 2 * _normal_sf(math.sqrt(chi2)))
