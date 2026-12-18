"""Structural checks for Kubernetes NetworkPolicies, KEDA scaler, and Terraform IaC (S9)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).parents[4]
# the files live outside backend/: present in a repo checkout (CI), absent in a backend-only copy
pytestmark = pytest.mark.skipif(
    not (ROOT / "infra" / "k8s").is_dir(), reason="needs the repository checkout"
)
K8S = ROOT / "infra" / "k8s" / "base"
TF = ROOT / "infra" / "terraform"


def test_k8s_base_manifests_and_network_policies_present() -> None:
    for name in (
        "datastores.yaml",
        "workloads.yaml",
        "frontend.yaml",
        "network-policies.yaml",
        "keda-scaledobject.yaml",
        "kustomization.yaml",
    ):
        assert (K8S / name).is_file(), f"missing {name}"

    netpol = (K8S / "network-policies.yaml").read_text()
    assert "name: default-deny-all" in netpol
    assert "policyTypes: [Ingress, Egress]" in netpol
    assert "name: allow-worker" in netpol
    # Worker allows ONLY postgres (5432) and egress-proxy (8444), never 0.0.0.0/0.
    worker_block = netpol.split("name: allow-worker")[1].split("name: allow-egress-proxy")[0]
    assert "0.0.0.0/0" not in worker_block
    assert "8444" in worker_block
    assert "5432" in worker_block

    # Egress proxy excludes RFC1918 and link-local ranges from public 0.0.0.0/0 egress.
    egress_block = netpol.split("name: allow-egress-proxy")[1]
    for cidr in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "127.0.0.0/8"):
        assert cidr in egress_block


def test_keda_scaledobject_scales_worker_on_queue_depth() -> None:
    keda = (K8S / "keda-scaledobject.yaml").read_text()
    assert "kind: ScaledObject" in keda
    assert "name: worker" in keda
    assert "minReplicaCount: 1" in keda
    assert "maxReplicaCount: 10" in keda
    assert "type: postgresql" in keda
    # forced RLS hides every job from a role with no tenant, so the query must be the function
    assert "lookup.due_job_count(" in keda
    assert "FROM delivery_jobs" not in keda


def test_the_egress_proxy_scales_with_the_workers() -> None:
    """One proxy for ten workers was killed for running out of memory."""
    scaled = {
        o["spec"]["scaleTargetRef"]["name"]: o["spec"]["triggers"][0]["metadata"]["query"]
        for o in _objects("keda-scaledobject.yaml")
        if o["kind"] == "ScaledObject"
    }
    assert set(scaled) == {"worker", "egress-proxy"}


def test_terraform_files_define_local_backend_keda_and_policies() -> None:
    for name in ("versions.tf", "variables.tf", "main.tf", "outputs.tf"):
        assert (TF / name).is_file(), f"missing {name}"
    versions = (TF / "versions.tf").read_text()
    assert 'backend "local"' in versions
    main_tf = (TF / "main.tf").read_text()
    assert 'resource "helm_release" "keda"' in main_tf
    assert '"pod-security.kubernetes.io/enforce" = "restricted"' in main_tf
    # one owner per object: the policies are the manifests', checked above and below
    assert "kubernetes_network_policy" not in main_tf


def _objects(name: str) -> list[dict[str, Any]]:
    return [d for d in yaml.safe_load_all((K8S / name).read_text()) if d]


def _pods() -> dict[str, dict[str, Any]]:
    return {
        o["metadata"]["name"]: o["spec"]["template"]["spec"]
        for name in ("datastores.yaml", "workloads.yaml", "frontend.yaml")
        for o in _objects(name)
        if o["kind"] != "Service"
    }


def test_every_pod_is_hardened_and_gets_only_its_own_certificate() -> None:
    """NFR-SEC-08, NFR-SEC-10."""
    pods = _pods()
    assert {"postgres", "valkey", "migrate", "partitions", "worker", "dashboard", "caddy"} <= set(
        pods
    )
    for name, pod in pods.items():
        assert pod["automountServiceAccountToken"] is False, name
        assert pod["securityContext"]["runAsNonRoot"] is True, name
        assert pod["securityContext"]["seccompProfile"] == {"type": "RuntimeDefault"}, name
        for container in pod["containers"]:
            context = container["securityContext"]
            assert context["readOnlyRootFilesystem"] is True, name
            assert context["allowPrivilegeEscalation"] is False, name
            assert context["capabilities"] == {"drop": ["ALL"]}, name
        certificates = [
            v["secret"]["secretName"]
            for v in pod["volumes"]
            if v.get("secret", {}).get("secretName", "").startswith("mtls-")
        ]
        expected = "migrate" if name == "partitions" else name  # both are webhook_owner
        assert certificates == [f"mtls-{expected}"], name


def test_each_pod_reads_only_the_secrets_it_uses() -> None:
    """ADR-0032: the bootstrap password stays in the postgres pod, the owner's out of the apps."""
    readers: dict[str, set[str]] = {}
    for name, pod in _pods().items():
        for container in pod["containers"]:
            for variable in container.get("env", []):
                if "valueFrom" in variable:
                    key = variable["valueFrom"]["secretKeyRef"]["key"]
                    readers.setdefault(key, set()).add(name)
    assert readers == {
        "postgres_password": {"postgres"},
        "owner_password": {"postgres"},
        "app_password": {"postgres"},
        "worker_password": {"postgres"},
        "scaler_password": {"postgres"},
        "owner_database_url": {"migrate", "partitions"},
        "app_database_url": {"ingestion-api", "management-api"},
        "worker_database_url": {"worker"},
        "cursor_key": {"ingestion-api", "management-api"},
    }


def test_only_the_egress_proxy_may_reach_the_internet() -> None:
    """NFR-SEC-07."""
    policies = {p["metadata"]["name"]: p["spec"] for p in _objects("network-policies.yaml")}
    internet = {
        name
        for name, spec in policies.items()
        for rule in spec.get("egress", [])
        if any("ipBlock" in to for to in rule.get("to", [{"ipBlock": "anywhere"}]))
    }
    assert internet == {"allow-egress-proxy"}


def test_postgres_has_a_connection_for_every_pool_at_full_scale() -> None:
    """Workers at maxReplicaCount once took every slot, and ingestion had none left."""
    args = _pods()["postgres"]["containers"][0]["args"]
    [limit] = [int(a.split("=")[1]) for a in args if a.startswith("max_connections=")]
    [scaler] = [
        o
        for o in _objects("keda-scaledobject.yaml")
        if o["kind"] == "ScaledObject" and o["spec"]["scaleTargetRef"]["name"] == "worker"
    ]
    pool = 15  # SQLAlchemy's default: 5 + 10 overflow
    assert limit >= pool * (scaler["spec"]["maxReplicaCount"] + 2) + 20
