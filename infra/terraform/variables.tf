variable "kubeconfig_path" {
  type        = string
  description = "Path to kubeconfig for the target k3d / Kubernetes cluster"
  default     = "~/.kube/config"
}

variable "namespace" {
  type    = string
  default = "webhook-platform"
}

variable "postgres_user" {
  type    = string
  default = "webhook_owner"
}

variable "postgres_password" {
  type      = string
  sensitive = true
}

variable "app_password" {
  type      = string
  sensitive = true
}

variable "worker_password" {
  type      = string
  sensitive = true
}

variable "cursor_key" {
  type      = string
  sensitive = true
}

variable "master_key" {
  type      = string
  sensitive = true
}

variable "install_keda" {
  type    = bool
  default = true
}

variable "worker_min_replicas" {
  type    = number
  default = 1
}

variable "worker_max_replicas" {
  type    = number
  default = 10
}
