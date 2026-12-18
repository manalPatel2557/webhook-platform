variable "kubeconfig_path" {
  type        = string
  description = "Path to kubeconfig for the target k3d / Kubernetes cluster"
  default     = "~/.kube/config"
}

variable "master_key" {
  type        = string
  sensitive   = true
  description = "Base64 of 32 bytes. Set it only to restore a backup made under that key; otherwise one is generated."
  default     = null
}

variable "install_keda" {
  type    = bool
  default = true
}
