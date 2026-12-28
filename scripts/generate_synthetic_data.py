"""Write the synthetic datasets used by the case study.

Every number here is invented for this portfolio project. The generator is
deterministic: rates are derived from recall, precision and fraud prevalence
so the weekly series are internally consistent (alerts = TP + FP).

    python scripts/generate_synthetic_data.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# week, recall, precision, fraud prevalence, PSI, p95 latency (ms), volume
WEEKS = [
    (1, 0.812, 0.402, 0.0200, 0.05, 172, 50_200),
    (2, 0.808, 0.398, 0.0200, 0.04, 174, 49_800),
    (3, 0.815, 0.405, 0.0200, 0.06, 171, 50_500),
    (4, 0.810, 0.399, 0.0200, 0.05, 175, 50_100),
    (5, 0.806, 0.396, 0.0200, 0.07, 173, 49_900),
    (6, 0.798, 0.366, 0.0200, 0.11, 174, 50_300),
    (7, 0.787, 0.341, 0.0200, 0.15, 176, 50_600),
    (8, 0.773, 0.312, 0.0200, 0.18, 177, 50_400),
    (9, 0.761, 0.289, 0.0200, 0.22, 178, 50_800),
    (10, 0.752, 0.271, 0.0200, 0.25, 180, 51_000),
    (11, 0.744, 0.257, 0.0200, 0.27, 181, 50_700),
    (12, 0.738, 0.246, 0.0200, 0.30, 183, 51_200),
]

AB_TEST = {
    "description": "Shadow A/B: both models scored the same evaluation set.",
    "n_transactions": 25_000,
    "n_fraud": 500,
    "sla_p95_ms": 250,
    "cost_false_negative": 450,
    "cost_false_positive": 30,
    "arms": {
        "champion": {"tp": 370, "fp": 1134, "p95_ms": 183},
        "challenger": {"tp": 428, "fp": 680, "p95_ms": 262},
    },
    # Per-fraud-case agreement between the two models (sums to n_fraud and
    # reproduces each arm's TP). Needed for the paired McNemar test.
    "paired_fraud_outcomes": {"both_caught": 358, "champion_only": 12, "challenger_only": 70, "neither": 60},
}

# Challenger false positives by region (legitimate transactions split evenly).
FAIRNESS = [
    ("North", 6_125, 140),
    ("South", 6_125, 140),
    ("East", 6_125, 140),
    ("West", 6_125, 260),
]


def main() -> None:
    DATA.mkdir(exist_ok=True)
    with open(DATA / "weekly_metrics.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "week",
                "transactions",
                "recall",
                "precision",
                "alert_rate",
                "wrongful_decline_rate",
                "psi",
                "p95_latency_ms",
            ]
        )
        for week, recall, precision, prev, psi, p95, volume in WEEKS:
            tp_rate = recall * prev  # caught fraud / all transactions
            alert_rate = tp_rate / precision  # (TP + FP) / all transactions
            wrongful = (alert_rate - tp_rate) / (1 - prev)  # FP / legitimate
            w.writerow([week, volume, recall, precision, round(alert_rate, 4), round(wrongful, 4), psi, p95])
    (DATA / "ab_test.json").write_text(json.dumps(AB_TEST, indent=2) + "\n")
    with open(DATA / "fairness_by_region.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["region", "legit_transactions", "wrongful_declines"])
        w.writerows(FAIRNESS)
    print(f"wrote synthetic data to {DATA}")


if __name__ == "__main__":
    main()
