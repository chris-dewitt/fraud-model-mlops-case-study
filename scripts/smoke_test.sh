#!/usr/bin/env bash
# POST the sample transaction through a temporary port-forward and print the decision.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${PORT:-8080}"

kubectl port-forward svc/fraud-api "${PORT}:80" >/dev/null 2>&1 &
PF=$!
trap 'kill "$PF" 2>/dev/null || true' EXIT

for _ in $(seq 1 20); do
  curl -fsS "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 && break
  sleep 0.5
done

curl -fsS "http://127.0.0.1:${PORT}/health"; echo
curl -fsS -X POST "http://127.0.0.1:${PORT}/predict" \
  -H 'Content-Type: application/json' \
  --data @scripts/sample_transaction.json; echo
