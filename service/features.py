"""Customer profile lookup from Redis, with a safe default when unavailable."""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass

log = logging.getLogger("fraud-api")
DEFAULT_USUAL_AMOUNT = 80.0


@dataclass(frozen=True)
class Profile:
    usual_amount: float
    source: str  # "redis" or "default"


class FeatureStore:
    def __init__(self, client=None):
        self._client = client

    @classmethod
    def from_env(cls) -> FeatureStore:
        host = os.getenv("REDIS_HOST")
        if not host:
            return cls(None)
        import redis  # imported lazily so tests and local runs need no Redis

        return cls(
            redis.Redis(
                host=host,
                port=int(os.getenv("REDIS_PORT", "6379")),
                password=os.getenv("REDIS_PASSWORD") or None,
                socket_timeout=0.05,
                socket_connect_timeout=0.05,
                decode_responses=True,
            )
        )

    def profile(self, customer_id: str) -> Profile:
        if self._client is None:
            return Profile(DEFAULT_USUAL_AMOUNT, "default")
        try:
            raw = self._client.hget(f"customer:{customer_id}", "usual_amount")
            if raw is not None:
                return Profile(float(raw), "redis")
        except Exception:  # feature store down or slow: degrade, don't fail the request
            log.warning("feature store unavailable; using default profile")
        return Profile(DEFAULT_USUAL_AMOUNT, "default")
