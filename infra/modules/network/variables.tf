variable "name_prefix" {
  description = "Prefixo dos nomes dos recursos."
  type        = string
}

variable "region" {
  description = "Regiao AWS (usada nos nomes de servico dos VPC Endpoints)."
  type        = string
}

variable "cidr_block" {
  description = "CIDR da VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "az_count" {
  description = "Quantidade de AZs/subnets privadas (o RDS exige ao menos 2)."
  type        = number
  default     = 2

  validation {
    condition     = var.az_count >= 2
    error_message = "O DB subnet group do RDS exige subnets em pelo menos 2 AZs."
  }
}

variable "enable_secretsmanager_endpoint" {
  description = "Cria o Interface Endpoint do Secrets Manager (~USD 0,01/h). Necessario so para a Lambda oltp-loader."
  type        = bool
  default     = true
}
