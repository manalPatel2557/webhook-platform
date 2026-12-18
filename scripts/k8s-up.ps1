# NFR-MAIN-04: one command from nothing to a running k3d cluster (Windows PowerShell). The same steps
# as scripts/k8s-up.sh, which explains them, but OpenTofu runs in its Docker image, as in the manifests
# job of ci.yml: no tofu.exe is needed. Run from the repository root.
param(
    [string]$Cluster = "webhook-platform"
)
$ErrorActionPreference = "Stop"
$ns = "webhook-platform"

function Invoke-Step([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Exe $($Arguments -join ' ') failed ($LASTEXITCODE)" }
}

if ("$env:TF_VAR_state_passphrase".Length -lt 16) {  # never print it
    throw "set TF_VAR_state_passphrase (16 characters or more) to the passphrase of the OpenTofu state: docs/operator-guide.md, section 9"
}

# Run on the cluster's own Docker network: a container cannot use the kubeconfig's address, a port of this
# PC. No --user as in ci.yml: it could not write a state that root made earlier. "-e NAME" hands a variable on
# without its value appearing here, and leaves it out if it is not set.
function Invoke-Tofu([string[]]$Arguments) {
    Invoke-Step docker (@("run", "--rm", "--network", "k3d-$Cluster", "-e", "HOME=/tmp",
        "-e", "TF_VAR_state_passphrase", "-e", "TF_VAR_master_key", "-e", "TF_VAR_install_keda",
        "-e", "TF_VAR_backup_age_recipient", "-e", "TF_VAR_kubeconfig_path=/kubeconfig",
        "-v", "$($tofuKubeconfig.FullName):/kubeconfig:ro",
        "-v", "$((Resolve-Path infra/terraform).Path):/t", "-w", "/t",
        "ghcr.io/opentofu/opentofu:1.9.0") + $Arguments)
}

# The container writes as root, and WSL keeps to that: the user of k8s-up.sh's OpenTofu could not write the
# same state. This opens only the Linux mode; Windows' own permissions still apply, and the state is encrypted.
function Open-TofuFiles {
    Invoke-Step docker @("run", "--rm", "--network", "none", "--entrypoint", "sh",
        "-v", "$((Resolve-Path infra/terraform).Path):/t", "-w", "/t", "ghcr.io/opentofu/opentofu:1.9.0",
        "-c", 'for f in .terraform terraform.tfstate*; do [ ! -e $f ] || chmod -R a+rwX $f; done')
}

$names = @(Invoke-Step k3d @("cluster", "list", "-o", "json") | Out-String | ConvertFrom-Json | ForEach-Object { $_.name })
$running = $names -contains $Cluster
if (-not $running) {
    Invoke-Step k3d @("cluster", "create", $Cluster, "--wait",
        "--k3s-arg", "--disable=traefik@server:0",
        "--kubeconfig-update-default=false", "--kubeconfig-switch-context=false")
}
$before = $env:KUBECONFIG
$manifests = New-TemporaryFile
$tofuKubeconfig = New-TemporaryFile  # holds the cluster's admin key, so it is deleted below
try {
    $env:KUBECONFIG = Invoke-Step k3d @("kubeconfig", "write", $Cluster)
    $config = [IO.File]::ReadAllText($env:KUBECONFIG) -replace "(?m)(?<=^\s*server:\s*)\S+", "https://k3d-$Cluster-serverlb:6443"
    [IO.File]::WriteAllText($tofuKubeconfig.FullName, $config)

    Invoke-Step docker @("build", "-t", "webhook-platform/backend:local", "./backend")
    Invoke-Step docker @("build", "-t", "webhook-platform/dashboard:local", "./dashboard")
    Invoke-Step docker @("build", "-t", "webhook-platform/backup:local", "./infra/backup")
    Invoke-Step k3d @("image", "import", "webhook-platform/backend:local", "webhook-platform/dashboard:local", "webhook-platform/backup:local", "-c", $Cluster)

    try {
        Invoke-Tofu @("init", "-input=false", "-lockfile=readonly")
        Invoke-Tofu @("apply", "-input=false", "-auto-approve")
    } finally {  # also after a failed apply, which may have written a state
        Open-TofuFiles
    }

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
    Remove-Item $manifests.FullName, $tofuKubeconfig.FullName
    $env:KUBECONFIG = $before
}
