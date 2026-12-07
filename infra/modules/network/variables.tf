variable "name_prefix" {
  description = "Prefixo dos nomes dos recursos."
  type        = string
}

variable "region" {
  description = "Regiao AWS (usada no nome de servico do VPC Endpoint)."
  type        = string
}

variable "vpc_id" {
  description = "VPC onde o RDS esta. null = VPC padrao da conta."
  type        = string
  default     = null
}
