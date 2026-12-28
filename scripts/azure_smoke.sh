#!/usr/bin/env bash
# Smoke-test a deployed API over HTTPS. Retries while a scaled-to-zero app cold-starts.
#   ./scripts/azure_smoke.sh https://fraud-api.<hash>.<region>.azurecontainerapps.io
set -euo pipefail
cd "$(dirname "$0")/.."
URL="${1:?usage: $0 <https-url>}"
[[ "$URL" == https://* ]] || { echo "URL must be https://" >&2; exit 1; }

for i in $(seq 1 30); do
  if curl -fsS -m 10 "$URL/health"; then echo; break; fi
  echo "waiting for cold start ($i)..." >&2
  sleep 5
done

curl -fsS -m 10 -X POST "$URL/predict" \
  -H 'Content-Type: application/json' \
  --data @scripts/sample_transaction.json
echo

# Internal surfaces must not be reachable from the internet.
for path in /docs /openapi.json; do
  code="$(curl -s -o /dev/null -w '%{http_code}' -m 10 "$URL$path")"
  [[ "$code" == "404" ]] || { echo "unexpected $code for $path" >&2; exit 1; }
done
echo "smoke test passed"
