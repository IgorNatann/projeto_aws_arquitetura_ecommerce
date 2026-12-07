variable "name_prefix" {
  description = "Prefixo dos nomes dos recursos (databases do Glue)."
  type        = string
}

variable "bucket_name" {
  description = "Bucket do data lake (existente, adotado por import)."
  type        = string
}

variable "account_id" {
  description = "Conta AWS (o root fica fora das negacoes do raw/, para recuperacao)."
  type        = string
}

variable "raw_access_principal_arns" {
  description = "Roles que podem ler/escrever no raw/ (Extractor e Bronze). Todo o resto e negado na bucket policy."
  type        = list(string)
}

variable "raw_retention_days" {
  description = "Dias ate expirar os arquivos de pouso (raw/rds_erp_ecommerce/); o Bronze guarda a copia validada."
  type        = number
  default     = 90
}

variable "tags" {
  description = "Tags proprias do bucket (alem das default_tags)."
  type        = map(string)
  default     = {}
}

variable "quarantine_retention_days" {
  description = "Dias ate expirar as linhas em quarentena da Silver."
  type        = number
  default     = 90
}

variable "athena_results_retention_days" {
  description = "Dias ate expirar os resultados de consultas do Athena."
  type        = number
  default     = 7
}
