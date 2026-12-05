variable "name_prefix" {
  description = "Prefixo dos nomes dos recursos."
  type        = string
}

variable "account_id" {
  description = "ID da conta (sufixo dos buckets, que precisam de nome globalmente unico)."
  type        = string
}

variable "force_destroy" {
  description = "Permite destruir buckets com objetos (true em dev, false em prod)."
  type        = bool
  default     = false
}

variable "athena_results_retention_days" {
  description = "Dias ate expirar os resultados de consultas do Athena."
  type        = number
  default     = 7
}
