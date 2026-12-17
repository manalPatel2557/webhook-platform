"""Structural checks for Kubernetes NetworkPolicies, KEDA scaler, and Terraform IaC (S9)."""

from pathlib import Path

import pytest

ROOT = Path(__file__).parents[4]
# the files live outside backend/: present in a repo checkout (CI), absent in a backend-only copy
pytestmark = pytest.mark.skipif(
    not (ROOT / "infra" / "k8s").is_dir(), reason="needs the repository checkout"
)
K8S = ROOT / "infra" / "k8s" / "base"
TF = ROOT / "infra" / "terraform"


def test_k8s_base_manifests_and_network_policies_present() -> None:
    for name in (
        "namespace.yaml",
        "datastores.yaml",
        "workloads.yaml",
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
    assert "delivery_jobs" in keda


def test_terraform_files_define_local_backend_keda_and_policies() -> None:
    for name in ("versions.tf", "variables.tf", "main.tf", "outputs.tf"):
        assert (TF / name).is_file(), f"missing {name}"
    versions = (TF / "versions.tf").read_text()
    assert 'backend "local"' in versions
    main_tf = (TF / "main.tf").read_text()
    assert 'resource "helm_release" "keda"' in main_tf
    assert 'resource "kubernetes_network_policy" "default_deny_all"' in main_tf
    assert 'resource "kubernetes_network_policy" "worker_restricted"' in main_tf
