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

variable "state_passphrase" {
  type        = string
  sensitive   = true
  description = "Encrypts the state, 16 characters or more. Set it with TF_VAR_state_passphrase only; if it is lost, so is the state."
}

variable "backup_age_recipient" {
  type        = string
  description = "The age public key cluster backups are encrypted to. Empty: the backup job refuses to run."
  default     = ""
}
