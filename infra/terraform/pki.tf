# Internal CA and one certificate per service (NFR-SEC-08, ADR-0034): what
# scripts/gen-mtls-certs.py does for Compose. The CA's key stays in the state and is never sent to
# the cluster. `tofu apply` renews what is within 30 days of expiry; restart the pods afterwards.

locals {
  services = {
    postgres       = ["postgres", "postgres.${local.namespace}.svc"]
    valkey         = ["valkey"]
    migrate        = ["migrate"] # also the partitions service: both connect as webhook_owner
    backup         = ["backup"]  # the backup CronJob
    ingestion-api  = ["ingestion-api", "localhost"]
    management-api = ["management-api", "localhost"]
    worker         = ["worker"]
    egress-proxy   = ["egress-proxy", "localhost"]
    dashboard      = ["dashboard"]
    caddy          = ["caddy"]
    keda           = ["keda"] # a client of postgres, in its own namespace
  }
  certificates = {
    for name in keys(local.services) : name => {
      "ca.crt"  = tls_self_signed_cert.ca.cert_pem
      "tls.crt" = tls_locally_signed_cert.service[name].cert_pem
      "tls.key" = tls_private_key.service[name].private_key_pem_pkcs8
    }
  }
}

resource "tls_private_key" "ca" {
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_self_signed_cert" "ca" {
  private_key_pem       = tls_private_key.ca.private_key_pem
  is_ca_certificate     = true
  set_subject_key_id    = true
  validity_period_hours = 43800 # 5 years
  early_renewal_hours   = 720
  allowed_uses          = ["cert_signing", "crl_signing"]
  subject {
    common_name = "webhook-platform-internal-ca"
  }
}

resource "tls_private_key" "service" {
  for_each    = local.services
  algorithm   = "ECDSA"
  ecdsa_curve = "P256"
}

resource "tls_cert_request" "service" {
  for_each        = local.services
  private_key_pem = tls_private_key.service[each.key].private_key_pem
  dns_names       = each.value
  subject {
    common_name = each.key
  }
}

resource "tls_locally_signed_cert" "service" {
  for_each              = local.services
  cert_request_pem      = tls_cert_request.service[each.key].cert_request_pem
  ca_private_key_pem    = tls_private_key.ca.private_key_pem
  ca_cert_pem           = tls_self_signed_cert.ca.cert_pem
  set_subject_key_id    = true
  validity_period_hours = 8760 # 1 year
  early_renewal_hours   = 720
  allowed_uses          = ["digital_signature", "server_auth", "client_auth"]
}

resource "kubernetes_secret" "certificate" {
  for_each = { for name, hosts in local.services : name => hosts if name != "keda" }
  metadata {
    name      = "mtls-${each.key}"
    namespace = kubernetes_namespace.platform.metadata[0].name
  }
  data = local.certificates[each.key]
}
