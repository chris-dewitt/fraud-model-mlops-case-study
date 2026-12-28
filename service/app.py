"""Fraud-scoring API.

GET  /health   liveness/readiness: no external calls, so a slow feature store
               never makes Kubernetes restart healthy pods.
POST /predict  score one card-not-present transaction.
"""

from __future__ import annotations

import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from service.features import FeatureStore
from service.metrics import DECISIONS, LATENCY, MODEL_INFO, PROFILE_FALLBACK, SCORE
from service.model import featurize, score

MODEL_VERSION = os.getenv("MODEL_VERSION", "v1")
DECLINE_THRESHOLD = float(os.getenv("DECLINE_THRESHOLD", "0.5"))
STEP_UP_BAND = float(os.getenv("STEP_UP_BAND", "0.15"))

log = logging.getLogger("fraud-api")
store = FeatureStore.from_env()


@asynccontextmanager
async def lifespan(_: FastAPI):
    MODEL_INFO.labels(model_version=MODEL_VERSION).set(1)
    port = os.getenv("METRICS_PORT")
    if port:  # separate listener; the public Service never routes to it
        from prometheus_client import start_http_server

        start_http_server(int(port))
    yield


app = FastAPI(
    title="Fraud scoring API",
    version=MODEL_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)  # no schema/docs in production


class Transaction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    transaction_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    customer_id: str = Field(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    amount: float = Field(gt=0, le=1_000_000)
    timestamp: AwareDatetime  # naive times are rejected: "late night" needs a real instant
    utc_offset_minutes: int = Field(default=0, ge=-720, le=840)
    txns_last_hour: int = Field(default=0, ge=0, le=1_000)
    distance_from_home_km: float = Field(default=0, ge=0, le=25_000)
    merchant_risk: float = Field(default=0.1, ge=0, le=1)
    new_device: bool = False


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "model_version": MODEL_VERSION}


@app.post("/predict")
def predict(txn: Transaction) -> dict[str, object]:
    started = time.perf_counter()
    profile = store.profile(txn.customer_id)
    if profile.source == "default":
        PROFILE_FALLBACK.inc()
    feats = featurize(
        txn.amount,
        profile.usual_amount,
        txn.txns_last_hour,
        txn.distance_from_home_km,
        txn.merchant_risk,
        txn.new_device,
        txn.timestamp,
        txn.utc_offset_minutes,
    )
    s = score(feats)
    if s.probability >= DECLINE_THRESHOLD:
        decision = "decline"
    elif s.probability >= DECLINE_THRESHOLD - STEP_UP_BAND:
        decision = "step_up"  # one-time passcode instead of a hard decline
    else:
        decision = "approve"
    DECISIONS.labels(decision=decision, model_version=MODEL_VERSION).inc()
    SCORE.observe(s.probability)
    LATENCY.observe(time.perf_counter() - started)
    # Log identifiers and outcome only; never the full request body.
    log.info("scored txn=%s decision=%s p=%.3f", txn.transaction_id, decision, s.probability)
    return {
        "transaction_id": txn.transaction_id,
        "model_version": MODEL_VERSION,
        "fraud_probability": round(s.probability, 4),
        "decision": decision,
        "profile_source": profile.source,
        "top_reasons": s.top_reasons() if decision != "approve" else [],
    }
