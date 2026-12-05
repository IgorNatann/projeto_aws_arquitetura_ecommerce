terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    archive = {
      source  = "hashicorp/archive"
      version = "~> 2.7"
    }
    http = {
      source  = "hashicorp/http"
      version = "~> 3.5"
    }
  }

  # Configuracao parcial: bucket, key e regiao vem de backend.hcl (gerado a partir
  # do output do infra/bootstrap e ignorado pelo git).
  #   terraform init -backend-config=backend.hcl
  backend "s3" {}
}
