# Provisions the webhook-platform namespace, secrets, KEDA helm release, NetworkPolicies,
# and Kubernetes workloads (NFR-MAIN-04, NFR-SCAL-04, NFR-SEC-10).

resource "kubernetes_namespace" "platform" {
  metadata {
    name = var.namespace
    labels = {
      "app.kubernetes.io/part-of" = "webhook-platform"
    }
  }
}

resource "kubernetes_secret" "webhook_secrets" {
  metadata {
    name      = "webhook-secrets"
    namespace = kubernetes_namespace.platform.metadata[0].name
  }

  data = {
    postgres_user      = var.postgres_user
    postgres_password  = var.postgres_password
    owner_database_url = "postgresql+asyncpg://${var.postgres_user}:${var.postgres_password}@postgres:5432/webhooks"
    app_database_url   = "postgresql+asyncpg://webhook_app:${var.app_password}@postgres:5432/webhooks"
    worker_database_url = "postgresql+asyncpg://webhook_worker:${var.worker_password}@postgres:5432/webhooks"
    keda_postgres_dsn  = "postgres://webhook_worker:${var.worker_password}@postgres:5432/webhooks?sslmode=disable"
    cursor_key         = var.cursor_key
    master_key         = var.master_key
  }
}

resource "helm_release" "keda" {
  count            = var.install_keda ? 1 : 0
  name             = "keda"
  repository       = "https://kedacore.github.io/charts"
  chart            = "keda"
  version          = "2.16.1"
  namespace        = "keda"
  create_namespace = true
}

resource "kubernetes_network_policy" "default_deny_all" {
  metadata {
    name      = "default-deny-all"
    namespace = kubernetes_namespace.platform.metadata[0].name
  }

  spec {
    pod_selector {}
    policy_types = ["Ingress", "Egress"]
  }
}

resource "kubernetes_network_policy" "worker_restricted" {
  metadata {
    name      = "allow-worker"
    namespace = kubernetes_namespace.platform.metadata[0].name
  }

  spec {
    pod_selector {
      match_labels = {
        app = "worker"
      }
    }
    policy_types = ["Ingress", "Egress"]

    ingress {
      ports {
        protocol = "TCP"
        port     = 8001
      }
      ports {
        protocol = "TCP"
        port     = 9100
      }
    }

    egress {
      to {
        pod_selector {
          match_labels = {
            app = "postgres"
          }
        }
      }
      ports {
        protocol = "TCP"
        port     = 5432
      }
    }

    egress {
      to {
        pod_selector {
          match_labels = {
            app = "egress-proxy"
          }
        }
      }
      ports {
        protocol = "TCP"
        port     = 8444
      }
    }
  }
}
