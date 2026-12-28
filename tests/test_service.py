from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from service.app import app
from service.features import FeatureStore
from service.model import is_late_night

client = TestClient(app)

BASE = {
    "transaction_id": "t-1",
    "customer_id": "c-1",
    "amount": 40.0,
    "timestamp": "2026-03-14T18:00:00Z",
}


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_ordinary_purchase_is_approved():
    body = client.post("/predict", json=BASE).json()
    assert body["decision"] == "approve"
    assert body["top_reasons"] == []


def test_risky_purchase_declined_with_three_reasons():
    risky = {**BASE, "amount": 2000, "txns_last_hour": 4, "distance_from_home_km": 1500, "new_device": True}
    body = client.post("/predict", json=risky).json()
    assert body["decision"] == "decline"
    assert len(body["top_reasons"]) == 3
    assert all(r["reason"] for r in body["top_reasons"])


@pytest.mark.parametrize(
    "bad",
    [
        {"amount": -5},
        {"customer_id": "../../etc"},
        {"utc_offset_minutes": 5000},
        {"unexpected_field": 1},
        {"timestamp": "2026-03-14T18:00:00"},  # no time zone
    ],
)
def test_invalid_input_rejected(bad):
    assert client.post("/predict", json={**BASE, **bad}).status_code == 422


def test_late_night_uses_cardholder_local_time():
    ts = datetime(2026, 3, 14, 7, 30, tzinfo=UTC)  # 07:30 UTC
    assert is_late_night(ts, 0) is False
    assert is_late_night(ts, -300) is True  # 02:30 in UTC-5
    assert is_late_night(ts, -480) is False  # 23:30 the night before in UTC-8


def test_feature_store_degrades_when_redis_fails():
    class Broken:
        def hget(self, *_):
            raise ConnectionError("down")

    assert FeatureStore(Broken()).profile("c-1").source == "default"


def test_predict_updates_metrics():
    from prometheus_client import REGISTRY

    def count(decision):
        return (
            REGISTRY.get_sample_value("fraud_decisions_total", {"decision": decision, "model_version": "v1"})
            or 0
        )

    before = count("approve")
    client.post("/predict", json=BASE)
    assert count("approve") == before + 1
    assert REGISTRY.get_sample_value("fraud_predict_seconds_count") >= 1


def test_no_openapi_or_docs_exposed():
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
