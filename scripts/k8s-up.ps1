# NFR-MAIN-04: one command from nothing to a running k3d cluster (Windows PowerShell). The same steps
# as scripts/k8s-up.sh, which explains them. Run from the repository root.
param(
    [string]$Cluster = "webhook-platform"
)
$ErrorActionPreference = "Stop"
$ns = "webhook-platform"

function Invoke-Step([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed ($LASTEXITCODE)" }
}

$tf = Get-Command tofu, terraform -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $tf) { throw "install OpenTofu (tofu)" }

$names = @(Invoke-Step k3d @("cluster", "list", "-o", "json") | Out-String | ConvertFrom-Json | ForEach-Object { $_.name })
$running = $names -contains $Cluster
if (-not $running) {
    Invoke-Step k3d @("cluster", "create", $Cluster, "--wait",
        "--k3s-arg", "--disable=traefik@server:0",
        "--kubeconfig-update-default=false", "--kubeconfig-switch-context=false")
}
$before = $env:KUBECONFIG
$manifests = New-TemporaryFile
try {
    $env:KUBECONFIG = Invoke-Step k3d @("kubeconfig", "write", $Cluster)
    $env:TF_VAR_kubeconfig_path = $env:KUBECONFIG

    Invoke-Step docker @("build", "-t", "webhook-platform/backend:local", "./backend")
    Invoke-Step docker @("build", "-t", "webhook-platform/dashboard:local", "./dashboard")
    Invoke-Step k3d @("image", "import", "webhook-platform/backend:local", "webhook-platform/dashboard:local", "-c", $Cluster)

    Invoke-Step $tf.Source @("-chdir=infra/terraform", "init", "-input=false")
    Invoke-Step $tf.Source @("-chdir=infra/terraform", "apply", "-input=false", "-auto-approve")

    Invoke-Step kubectl @("kustomize", "--load-restrictor", "LoadRestrictionsNone", "infra/k8s/base", "-o", $manifests.FullName)
    Invoke-Step kubectl @("-n", $ns, "delete", "job", "migrate", "--ignore-not-found")
    Invoke-Step kubectl @("apply", "-f", $manifests.FullName, "-l", "tier!=app")
    Invoke-Step kubectl @("-n", $ns, "wait", "--for=condition=complete", "job/migrate", "--timeout=300s")
    Invoke-Step kubectl @("apply", "-f", $manifests.FullName)
    if ($running) { Invoke-Step kubectl @("-n", $ns, "rollout", "restart", "deployment", "-l", "tier=app") }
    foreach ($d in Invoke-Step kubectl @("-n", $ns, "get", "deployment", "-o", "name")) {
        Invoke-Step kubectl @("-n", $ns, "rollout", "status", $d, "--timeout=300s")
    }
    "Running. Open it with:  kubectl --kubeconfig $($env:KUBECONFIG) -n $ns port-forward service/caddy 8000:8080"
} finally {
    Remove-Item $manifests.FullName
    $env:KUBECONFIG = $before
    Remove-Item Env:TF_VAR_kubeconfig_path -ErrorAction SilentlyContinue
}
