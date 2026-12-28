# Serving platform: design notes

Short version. The full rationale, with code, is in [technical-spec.md](technical-spec.md#5-kubernetes-platform).

The scoring API runs on Kubernetes with three replicas behind a load balancer, a Redis feature store and CPU-based autoscaling. Manifests are in [`deploy/k8s/`](../deploy/k8s).

## Zero-downtime updates
`maxSurge: 1, maxUnavailable: 0` means Kubernetes brings up a new pod and waits for it to pass readiness before retiring an old one, so serving capacity never falls below three pods. Allowing one pod to be unavailable would make rollouts faster, but during a traffic spike two pods would carry the full load. A short `preStop` sleep covers the gap between a pod receiving SIGTERM and being removed from the Service's endpoints, which is where requests otherwise get dropped. `scripts/zero_downtime_check.sh` verifies this from inside the cluster, because `kubectl port-forward` sticks to one pod and reports false failures during a rollout.

## Why probes hit `/health`, not `/predict`
`/health` is a cheap GET with no external calls. If probes went through `/predict`, a slow Redis would mark healthy pods unready or restart them in a loop, probe traffic would inflate CPU and skew autoscaling, and fake transactions would land in the logs and metrics. The API also degrades gracefully: if Redis is unreachable it scores with a default profile instead of failing.

## Autoscaling
The HPA targets 40% of the 100m CPU request, between 3 and 8 pods. If traffic doubles, utilization roughly doubles and the HPA scales out in proportion (desired = current x observed / target, so 3 pods at 80% become 6). At 8 pods it stops. Each pod is then throttled at its 250m limit, latency climbs and requests may time out until load drops or someone raises `maxReplicas` or adds nodes. That ceiling, and the challenger's slower inference, matter for the 250 ms SLA: more CPU per pod is one of the planned latency fixes.

## Blue-green as the rollback path
[`deploy/k8s/blue-green/`](../deploy/k8s/blue-green) runs two versions side by side, and the Service selector decides which one gets traffic. Switching is instant, and switching back is the rollback (`scripts/bluegreen_switch.sh`).

## Security choices
- Containers run as a fixed non-root UID with a read-only root filesystem, all Linux capabilities dropped, no privilege escalation and the default seccomp profile.
- Pods don't mount a service-account token, since the API never calls the Kubernetes API.
- Redis is ClusterIP-only, and a NetworkPolicy lets only API pods reach it. In production it would be a managed cache with auth and TLS, with the password from a Secret.
- The API rejects unknown fields and out-of-range values, disables interactive docs, and logs IDs and decisions only, never request bodies.
- CI runs with read-only repository permissions, and manifest tests fail if a container loses these settings or uses a `:latest` image.
