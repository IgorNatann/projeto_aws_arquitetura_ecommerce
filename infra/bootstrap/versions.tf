terraform {
  required_version = ">= 1.10"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }

  # State LOCAL de proposito: este modulo cria o bucket que guarda o state
  # dos demais ambientes (problema do ovo e da galinha). O terraform.tfstate
  # gerado aqui e ignorado pelo git; guarde-o com cuidado ou reimporte o bucket.
}
