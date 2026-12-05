variable "name_prefix" {
  description = "Prefixo dos nomes dos recursos."
  type        = string
}

variable "vpc_id" {
  description = "VPC do banco."
  type        = string
}

variable "subnet_ids" {
  description = "Subnets privadas (ao menos 2 AZs)."
  type        = list(string)
}

variable "allowed_security_group_ids" {
  description = "Security groups autorizados a conectar na porta 5432."
  type        = list(string)
}

variable "engine_major_version" {
  description = "Versao major do PostgreSQL. Manter igual a do Docker (compose.yaml)."
  type        = string
  default     = "16"
}

variable "instance_class" {
  description = "Classe da instancia (Free Tier: db.t4g.micro)."
  type        = string
  default     = "db.t4g.micro"
}

variable "allocated_storage_gb" {
  description = "Armazenamento gp3 em GB (Free Tier: ate 20)."
  type        = number
  default     = 20
}

variable "database_name" {
  description = "Banco criado na instancia. Os scripts de sql/aws/ assumem 'ecommerce'."
  type        = string
  default     = "ecommerce"
}

variable "master_username" {
  description = "Usuario mestre (a senha fica no Secrets Manager, gerenciada pelo RDS)."
  type        = string
  default     = "oltp_admin"
}

variable "backup_retention_days" {
  description = "Dias de backup automatico."
  type        = number
  default     = 1
}

variable "deletion_protection" {
  description = "Protege a instancia contra destroy."
  type        = bool
  default     = false
}
