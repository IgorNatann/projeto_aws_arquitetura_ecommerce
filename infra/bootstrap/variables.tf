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

variable "noncurrent_version_retention_days" {
  description = "Por quantos dias manter versoes antigas do state."
  type        = number
  default     = 90
}
