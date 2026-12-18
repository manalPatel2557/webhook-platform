# What the manifests in infra/k8s/base need before they start: namespaces, generated secrets, one
# mTLS certificate per service, and KEDA (NFR-MAIN-04, NFR-SCAL-04, NFR-SEC-08). The manifests own
# the workloads and the network policies; scripts/k8s-up.* runs both.

locals {
  namespace = "webhook-platform" # the manifests name it too
}

resource "kubernetes_namespace" "platform" {
  metadata {
    name = local.namespace
    labels = {
      "app.kubernetes.io/part-of" = "webhook-platform"
      # NFR-SEC-10: the API server refuses a pod that is root, privileged or keeps capabilities
      "pod-security.kubernetes.io/enforce" = "restricted"
    }
  }

  lifecycle {
    # set by the release overlay (ADR-0036); removing it here would switch the signature check off
    ignore_changes = [metadata[0].labels["policy.sigstore.dev/include"]]
  }
}

# ---- secrets: made once, kept in the state ----

resource "random_password" "database" {
  for_each = toset(["bootstrap", "owner", "app", "worker", "scaler"])
  length   = 40
  special  = false # used inside connection URLs
}

resource "random_password" "cursor_key" {
  length  = 48
  special = false
}

resource "random_bytes" "master_key" {
  length = 32
}

locals {
  db = { for role, p in random_password.database : role => p.result }
  # KEDA calls from its own namespace, and mounts its certificate (below) at /webhook-pki
  keda_tls = "sslmode=verify-full&sslrootcert=/webhook-pki/ca.crt&sslcert=/webhook-pki/tls.crt&sslkey=/webhook-pki/tls.key"
}

resource "kubernetes_secret" "webhook_secrets" {
  metadata {
    name      = "webhook-secrets"
    namespace = kubernetes_namespace.platform.metadata[0].name
  }

  data = {
    # the bootstrap superuser (ADR-0032): only the postgres pod reads it
    postgres_password    = local.db["bootstrap"]
    owner_password       = local.db["owner"]
    app_password         = local.db["app"]
    worker_password      = local.db["worker"]
    scaler_password      = local.db["scaler"]
    owner_database_url   = "postgresql+asyncpg://webhook_owner:${local.db["owner"]}@postgres:5432/webhooks"
    app_database_url     = "postgresql+asyncpg://webhook_app:${local.db["app"]}@postgres:5432/webhooks"
    worker_database_url  = "postgresql+asyncpg://webhook_worker:${local.db["worker"]}@postgres:5432/webhooks"
    keda_postgres_dsn    = "postgres://webhook_scaler:${local.db["scaler"]}@postgres.${local.namespace}.svc:5432/webhooks?${local.keda_tls}"
    backup_age_recipient = var.backup_age_recipient
    cursor_key           = random_password.cursor_key.result
    master_key           = coalesce(var.master_key, random_bytes.master_key.base64)
  }
}

# ---- KEDA ----

resource "kubernetes_namespace" "keda" {
  count = var.install_keda ? 1 : 0
  metadata {
    name = "keda"
  }
}

resource "kubernetes_secret" "keda_certificate" {
  count = var.install_keda ? 1 : 0
  metadata {
    name      = "webhook-mtls"
    namespace = kubernetes_namespace.keda[0].metadata[0].name
  }
  data = local.certificates["keda"]
}

resource "helm_release" "keda" {
  count      = var.install_keda ? 1 : 0
  name       = "keda"
  repository = "https://kedacore.github.io/charts"
  chart      = "keda"
  version    = "2.16.1"
  namespace  = kubernetes_namespace.keda[0].metadata[0].name

  values = [yamlencode({
    podSecurityContext = { operator = { runAsNonRoot = true, fsGroup = 1000 } } # may read the key below
    volumes = {
      keda = {
        extraVolumes      = [{ name = "webhook-pki", secret = { secretName = "webhook-mtls", defaultMode = 288 } }] # 0440
        extraVolumeMounts = [{ name = "webhook-pki", mountPath = "/webhook-pki", readOnly = true }]
      }
    }
  })]

  depends_on = [kubernetes_secret.keda_certificate]
}
