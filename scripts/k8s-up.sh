#!/usr/bin/env sh
# NFR-MAIN-04: one command from nothing to a running k3d cluster: cluster, images, OpenTofu
# (namespaces, secrets, certificates, KEDA), migrations, workloads. Run it again to deploy the
# current checkout. Needs docker, k3d, kubectl and tofu; run from the repository root.
# TF_VAR_state_passphrase must hold the passphrase of the OpenTofu state (docs/operator-guide.md).
# It uses k3d's own kubeconfig file, so your current kubectl context is neither used nor changed.
set -eu

CLUSTER="${WEBHOOK_K3D_CLUSTER:-webhook-platform}"
NS=webhook-platform
case "$(uname -s)" in
  MINGW*|MSYS*)  # Git Bash: Windows may block tofu.exe, so use the tofu of the default WSL distribution
    tofu() {  # WSLENV hands the variables on by name (/p converts the path), so no value is in a command
      names=TF_VAR_state_passphrase:TF_VAR_kubeconfig_path/p
      for v in TF_VAR_master_key TF_VAR_install_keda TF_VAR_backup_age_recipient; do
        if [ -n "$(printenv "$v")" ]; then names=$names:$v; fi  # WSL would pass an unset one on as empty
      done
      MSYS_NO_PATHCONV=1 WSLENV=$names wsl.exe --cd "$(pwd -W)" -e tofu "$@"
    } ;;
esac
tofu version >/dev/null || { echo "install OpenTofu (tofu; on Windows, inside WSL); Terraform cannot read the encrypted state" >&2; exit 1; }
TF_VAR_state_passphrase=${TF_VAR_state_passphrase:-}
if [ "${#TF_VAR_state_passphrase}" -lt 16 ]; then  # never print it
  echo "set TF_VAR_state_passphrase (16 characters or more) to the passphrase of the OpenTofu state: docs/operator-guide.md, section 9" >&2
  exit 1
fi
export TF_VAR_state_passphrase

running=true
if ! k3d cluster list "$CLUSTER" >/dev/null 2>&1; then
  running=false
  k3d cluster create "$CLUSTER" --wait --k3s-arg '--disable=traefik@server:0' \
    --kubeconfig-update-default=false --kubeconfig-switch-context=false
fi
KUBECONFIG=$(k3d kubeconfig write "$CLUSTER")
TF_VAR_kubeconfig_path=$KUBECONFIG
export KUBECONFIG TF_VAR_kubeconfig_path

docker build -t webhook-platform/backend:local ./backend
docker build -t webhook-platform/dashboard:local ./dashboard
docker build -t webhook-platform/backup:local ./infra/backup
k3d image import webhook-platform/backend:local webhook-platform/dashboard:local webhook-platform/backup:local -c "$CLUSTER"

tofu -chdir=infra/terraform init -input=false -lockfile=readonly
tofu -chdir=infra/terraform apply -input=false -auto-approve

manifests=$(mktemp)
trap 'rm -f "$manifests"' EXIT
kubectl kustomize --load-restrictor LoadRestrictionsNone infra/k8s/base >"$manifests"
# the databases and the migrations first: the new code needs the new schema
kubectl -n "$NS" delete job migrate --ignore-not-found
kubectl apply -f "$manifests" -l 'tier!=app'
kubectl -n "$NS" wait --for=condition=complete job/migrate --timeout=300s
kubectl apply -f "$manifests"
if $running; then  # the image tag did not change, so say that the image did
  kubectl -n "$NS" rollout restart deployment -l tier=app
fi
for d in $(kubectl -n "$NS" get deployment -o name); do
  kubectl -n "$NS" rollout status "$d" --timeout=300s
done
echo "Running. Open it with:  kubectl --kubeconfig $KUBECONFIG -n $NS port-forward service/caddy 8000:8080"
