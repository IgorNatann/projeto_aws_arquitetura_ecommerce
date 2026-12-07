variable "identifier" {
  description = "Identificador da instancia RDS (tambem e o nome do security group dedicado)."
  type        = string
}

variable "vpc_id" {
  description = "VPC do banco."
  type        = string
}

variable "db_subnet_group_name" {
  description = "DB subnet group existente (o da VPC padrao, criado pelo console)."
  type        = string
}

variable "security_group_description" {
  description = "Descricao do security group. Mudar recria o SG, entao fica igual a original."
  type        = string
}

variable "allowed_security_group_ids" {
  description = "Security groups autorizados a conectar na porta 5432 (Lambdas)."
  type        = list(string)
  default     = []
}

variable "engine_version" {
  description = "Versao do PostgreSQL (major.minor). Manter a major igual a do Docker (compose.yaml)."
  type        = string
  default     = "18.3"
}

variable "instance_class" {
  description = "Classe da instancia (Free plan: db.t4g.micro ou db.t3.micro)."
  type        = string
  default     = "db.t4g.micro"
}

variable "allocated_storage_gb" {
  description = "Armazenamento em GB (Free plan: ate 20)."
  type        = number
  default     = 20

  validation {
    condition     = var.allocated_storage_gb <= 20
    error_message = "Acima de 20 GB sai do Free plan."
  }
}

variable "storage_type" {
  description = "Tipo de armazenamento (gp2, como foi criado; trocar dispara otimizacao do volume)."
  type        = string
  default     = "gp2"
}

variable "master_username" {
  description = "Usuario mestre definido na criacao (mudar recria a instancia)."
  type        = string
}

variable "publicly_accessible" {
  description = "Endpoint com IP publico (acesso restrito por IP no security group)."
  type        = bool
  default     = true
}

variable "backup_retention_days" {
  description = "Dias de backup automatico."
  type        = number
  default     = 1
}

variable "deletion_protection" {
  description = "Protege a instancia contra destroy."
  type        = bool
  default     = true
}

variable "tags" {
  description = "Tags proprias da instancia e do security group (alem das default_tags)."
  type        = map(string)
  default     = {}
}
