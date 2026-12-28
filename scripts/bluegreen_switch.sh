#!/usr/bin/env bash
# Point the blue-green Service at a track. Run with the other color to roll back.
#   ./scripts/bluegreen_switch.sh green
set -euo pipefail
TARGET="${1:?usage: $0 blue|green}"
case "$TARGET" in blue|green) ;; *) echo "track must be blue or green" >&2; exit 1 ;; esac

kubectl rollout status "deployment/fraud-api-${TARGET}" --timeout=120s
kubectl patch service fraud-api-bg --type=merge \
  -p "{\"spec\":{\"selector\":{\"app\":\"fraud-api-bg\",\"track\":\"${TARGET}\"}}}"
kubectl get service fraud-api-bg -o jsonpath='{.spec.selector}'; echo
