output "namespace" {
  value = kubernetes_namespace.platform.metadata[0].name
}

output "secret_name" {
  value = kubernetes_secret.webhook_secrets.metadata[0].name
}

output "keda_installed" {
  value = var.install_keda
}
