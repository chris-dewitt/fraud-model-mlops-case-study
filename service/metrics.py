"""Prometheus metrics for the scoring API.

Served on a SEPARATE port (METRICS_PORT, default off) that the Kubernetes
Service does not expose, so internal telemetry never reaches the public
load balancer. Prometheus scrapes pods directly.
"""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

DECISIONS = Counter("fraud_decisions_total", "Scoring decisions by outcome.", ["decision", "model_version"])
SCORE = Histogram(
    "fraud_score",
    "Distribution of fraud probabilities (drift signal on the output).",
    buckets=(0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)
LATENCY = Histogram(
    "fraud_predict_seconds",
    "Server-side /predict latency.",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.15, 0.2, 0.25, 0.5, 1.0),
)
PROFILE_FALLBACK = Counter(
    "fraud_profile_fallback_total", "Requests scored with the default profile (feature store miss or outage)."
)
MODEL_INFO = Gauge("fraud_model_info", "Loaded model version (value is always 1).", ["model_version"])
