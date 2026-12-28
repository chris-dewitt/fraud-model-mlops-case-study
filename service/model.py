"""A small, transparent fraud scorer with per-feature reason codes.

This is a stand-in for a trained model: a logistic score over six engineered
features. Its value for the case study is that every decision comes with the
features that drove it, which is what adverse-action notices need.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

WEIGHTS = {
    "amount_vs_usual": 0.9,        # log2(amount / customer's usual amount), floored at 0
    "txns_last_hour": 0.55,        # count of other card transactions in the past hour
    "distance_from_home": 0.6,     # log10(1 + km from home)
    "merchant_risk": 2.2,          # 0-1 historical fraud rate band for the merchant
    "new_device": 1.6,             # 1 if the device has not been seen on this account
    "late_night": 0.8,             # 1 if 00:00-05:00 in the CARDHOLDER'S local time
}
BIAS = -6.0

REASONS = {
    "amount_vs_usual": "The amount was higher than you usually spend.",
    "txns_last_hour": "Several purchases were attempted on your card within the last hour.",
    "distance_from_home": "The purchase was made far from your usual location.",
    "merchant_risk": "The merchant has a higher-than-normal history of fraud.",
    "new_device": "It came from a device we have not seen you use before.",
    "late_night": "It was made at an unusual late-night hour for you.",
}


@dataclass(frozen=True)
class Score:
    probability: float
    contributions: dict[str, float]

    def top_reasons(self, k: int = 3) -> list[dict[str, object]]:
        ranked = sorted(self.contributions.items(), key=lambda kv: kv[1], reverse=True)
        return [
            {"feature": f, "contribution": round(c, 3), "reason": REASONS[f]}
            for f, c in ranked[:k] if c > 0
        ]


def is_late_night(ts: datetime, utc_offset_minutes: int) -> bool:
    """Late night is judged in the cardholder's local time, not the server's.
    Computing it in one fixed zone made ordinary evening purchases in western
    time zones look like 2 a.m. activity (see docs/case-study.md, section 5)."""
    local = ts.astimezone(timezone.utc) + timedelta(minutes=utc_offset_minutes)
    return 0 <= local.hour < 5


def featurize(amount: float, usual_amount: float, txns_last_hour: int,
              distance_km: float, merchant_risk: float, new_device: bool,
              ts: datetime, utc_offset_minutes: int) -> dict[str, float]:
    return {
        "amount_vs_usual": max(0.0, math.log2(max(amount, 0.01) / max(usual_amount, 1.0))),
        "txns_last_hour": float(txns_last_hour),
        "distance_from_home": math.log10(1 + distance_km),
        "merchant_risk": merchant_risk,
        "new_device": 1.0 if new_device else 0.0,
        "late_night": 1.0 if is_late_night(ts, utc_offset_minutes) else 0.0,
    }


def score(features: dict[str, float]) -> Score:
    contrib = {f: WEIGHTS[f] * v for f, v in features.items()}
    logit = BIAS + sum(contrib.values())
    return Score(1 / (1 + math.exp(-logit)), contrib)
