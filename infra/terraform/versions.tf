# NFR-MAIN-04: OpenTofu infrastructure definition (zero-cost local state). The state holds every
# secret and the internal CA's key, so it is encrypted; back it up and its passphrase apart (docs/operator-guide.md).
terraform {
  required_version = ">= 1.8.0" # OpenTofu only: HashiCorp Terraform has no `encryption` block

  backend "local" {
    path = "terraform.tfstate"
  }

  # The method is fixed here and only the passphrase comes from the environment. With TF_ENCRYPTION the
  # whole block would: forgetting it would write the state in plain text instead of stopping.
  encryption {
    key_provider "pbkdf2" "v1" { # never rename: the name is stored with the encrypted state
      passphrase = var.state_passphrase
    }
    method "aes_gcm" "v1" {
      keys = key_provider.pbkdf2.v1
    }
    method "unencrypted" "migration" {}

    state {
      method = method.aes_gcm.v1
      # TEMPORARY: reads a state written before encryption. Once `grep -c encrypted_data terraform.tfstate`
      # prints 1 or more, remove this fallback and the method above, and set `enforced = true` here.
      fallback {
        method = method.unencrypted.migration
      }
    }
    plan {
      method   = method.aes_gcm.v1
      enforced = true
    }
  }

  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = "~> 2.35"
    }
    helm = {
      source  = "hashicorp/helm"
      version = "~> 2.17"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.0"
    }
  }
}

provider "kubernetes" {
  config_path = var.kubeconfig_path
}

provider "helm" {
  kubernetes {
    config_path = var.kubeconfig_path
  }
}
