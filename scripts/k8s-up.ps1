# NFR-MAIN-04: One-command local k3d cluster + OpenTofu/kubectl deployment (Windows PowerShell).
param(
    [string]$Cluster = "webhook-platform"
)
$ErrorActionPreference = "Stop"

$existing = k3d cluster list $Cluster 2>$null
if ($LASTEXITCODE -ne 0) {
    k3d cluster create $Cluster --agents 1 --wait
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

docker build -t webhook-platform/backend:local ./backend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
k3d image import webhook-platform/backend:local -c $Cluster
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (Get-Command tofu -ErrorAction SilentlyContinue) {
    tofu -chdir=infra/terraform init -input=false
    tofu -chdir=infra/terraform apply -auto-approve
} elseif (Get-Command terraform -ErrorAction SilentlyContinue) {
    terraform -chdir=infra/terraform init -input=false
    terraform -chdir=infra/terraform apply -auto-approve
}

kubectl apply -k infra/k8s/base
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
kubectl -n webhook-platform rollout status deployment/worker --timeout=120s
