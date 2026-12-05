variable "region" {
  description = "Regiao AWS do projeto."
  type        = string
  default     = "us-east-2"
}

variable "project" {
  description = "Nome curto do projeto, usado como prefixo dos recursos."
  type        = string
  default     = "ecom-dp"
}

variable "environment" {
  description = "Nome do ambiente."
  type        = string
  default     = "dev"
}
