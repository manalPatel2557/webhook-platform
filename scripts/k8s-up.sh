#!/usr/bin/env sh
# NFR-MAIN-04: One-command local k3d cluster + OpenTofu/kubectl deployment (free OSS stack).
set -eu

CLUSTER="${WEBHOOK_K3D_CLUSTER:-webhook-platform}"

if ! k3d cluster list "$CLUSTER" >/dev/null 2>&1; then
  k3d cluster create "$CLUSTER" --agents 1 --wait
fi

docker build -t webhook-platform/backend:local ./backend
k3d image import webhook-platform/backend:local -c "$CLUSTER"

if command -v tofu >/dev/null 2>&1; then
  tofu -chdir=infra/terraform init -input=false
  tofu -chdir=infra/terraform apply -auto-approve
elif command -v terraform >/dev/null 2>&1; then
  terraform -chdir=infra/terraform init -input=false
  terraform -chdir=infra/terraform apply -auto-approve
fi

kubectl apply -k infra/k8s/base
kubectl -n webhook-platform rollout status deployment/worker --timeout=120s
