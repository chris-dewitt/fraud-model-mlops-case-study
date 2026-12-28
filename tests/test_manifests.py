"""Guardrails on the Kubernetes manifests: availability and pod security."""

from pathlib import Path

import yaml

K8S = Path(__file__).resolve().parent.parent / "deploy" / "k8s"


def docs():
    for f in sorted(K8S.rglob("*.yaml")):
        for d in yaml.safe_load_all(f.read_text()):
            if d:
                yield f.name, d


def deployments():
    return [(n, d) for n, d in docs() if d["kind"] == "Deployment"]


def test_all_manifests_parse():
    assert len(list(docs())) >= 9


def test_api_rollout_never_reduces_capacity():
    d = next(d for _, d in deployments() if d["metadata"]["name"] == "fraud-api")
    assert d["spec"]["replicas"] >= 3
    assert d["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0


def test_every_container_is_hardened():
    for name, d in deployments():
        pod = d["spec"]["template"]["spec"]
        assert pod["securityContext"]["runAsNonRoot"] is True, name
        assert pod["automountServiceAccountToken"] is False, name
        for c in pod["containers"]:
            sc = c["securityContext"]
            assert sc["allowPrivilegeEscalation"] is False, name
            assert sc["readOnlyRootFilesystem"] is True, name
            assert sc["capabilities"]["drop"] == ["ALL"], name
            assert "limits" in c["resources"], name
            assert not c["image"].endswith(":latest"), name


def test_redis_is_internal_only():
    svc = next(d for _, d in docs() if d["kind"] == "Service" and d["metadata"]["name"] == "redis")
    assert svc["spec"]["type"] == "ClusterIP"


def test_hpa_floor_matches_deployment():
    hpa = next(d for _, d in docs() if d["kind"] == "HorizontalPodAutoscaler")
    assert hpa["spec"]["minReplicas"] == 3


def test_metrics_port_is_not_published_by_the_service():
    svc = next(d for _, d in docs() if d["kind"] == "Service" and d["metadata"]["name"] == "fraud-api")
    assert {p["targetPort"] for p in svc["spec"]["ports"]} == {"http"}


def test_disruption_budget_protects_the_api():
    pdb = next(d for _, d in docs() if d["kind"] == "PodDisruptionBudget")
    assert pdb["spec"]["minAvailable"] >= 2
