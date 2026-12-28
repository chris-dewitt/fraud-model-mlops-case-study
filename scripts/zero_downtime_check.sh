#!/usr/bin/env bash
# Roll the API to a new image while a pod INSIDE the cluster hammers /health,
# then report how many requests failed. Running the loop in-cluster avoids
# false failures from `kubectl port-forward`, which pins to one pod.
#
#   ./scripts/zero_downtime_check.sh fraud-api:v2
set -euo pipefail
NEW_IMAGE="${1:?usage: $0 <new-image>}"
PROBE=rollout-probe
DURATION="${DURATION:-150}"   # seconds of traffic; must outlast the rollout

kubectl delete pod "$PROBE" --ignore-not-found >/dev/null
# shellcheck disable=SC2016  # the loop is expanded inside the probe pod, not here
kubectl run "$PROBE" --image=curlimages/curl:8.12.1 --restart=Never --env="DURATION=${DURATION}" --command -- \
  sh -c 'ok=0; fail=0; end=$(( $(date +%s) + ${DURATION} ));
         while [ "$(date +%s)" -lt "$end" ]; do
           if curl -fsS -m 2 http://fraud-api/health >/dev/null; then ok=$((ok+1)); else fail=$((fail+1)); fi
           sleep 0.1
         done; echo "ok=$ok failed=$fail"' >/dev/null
kubectl wait --for=condition=Ready pod/"$PROBE" --timeout=60s >/dev/null

kubectl set image deployment/fraud-api api="$NEW_IMAGE"
kubectl rollout status deployment/fraud-api --timeout=180s

kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/"$PROBE" --timeout=$((DURATION + 60))s >/dev/null
kubectl logs "$PROBE"
kubectl delete pod "$PROBE" >/dev/null
