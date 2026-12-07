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

variable "lambda_layer_arn" {
  description = "Layer AWS SDK for pandas (pandas, pyarrow, pg8000) para Python 3.12 arm64. Conferir a versao em https://aws-sdk-pandas.readthedocs.io/en/stable/layers.html"
  type        = string
  default     = "arn:aws:lambda:us-east-2:336392948345:layer:AWSSDKPandas-Python312-Arm64:32"
}

variable "log_retention_days" {
  description = "Retencao dos logs no CloudWatch."
  type        = number
  default     = 14
}

# --- Recursos existentes adotados por import (ADR 0007) -------------------------

variable "rds_identifier" {
  description = "Identificador do RDS criado no console."
  type        = string
  default     = "database-erp-postgres-rds-pipeline"
}

variable "rds_security_group_id" {
  description = "Security group dedicado do RDS (usado so no import)."
  type        = string
  default     = "sg-0448d62324ce9d254"
}

variable "rds_security_group_description" {
  description = "Descricao original do security group do RDS (mudar recria o SG)."
  type        = string
  default     = "Permite acesso externo ao ERP."
}

variable "rds_db_subnet_group_name" {
  description = "DB subnet group do RDS (o da VPC padrao, criado pelo console)."
  type        = string
  default     = "default-vpc-0aa893ad9a32f3f73"
}

variable "rds_master_username" {
  description = "Usuario mestre do RDS (definido na criacao)."
  type        = string
  default     = "root"
}

variable "rds_deletion_protection" {
  description = "Protecao contra destroy do RDS (ligada: o banco guarda os dados do projeto)."
  type        = bool
  default     = true
}

variable "oltp_database_name" {
  description = "Banco do RDS onde esta o schema rds_erp_ecommerce (lido pelo Extractor)."
  type        = string
  default     = "ecommerce"
}

variable "data_lake_bucket" {
  description = "Bucket do data lake criado no console (um prefixo por camada)."
  type        = string
  default     = "amnz-s3-datalake-ecommerce"
}

variable "dq_max_quarantine_ratio" {
  description = "Fracao maxima de linhas em quarentena por entidade antes de o pipeline falhar (Data Quality)."
  type        = number
  default     = 0.05
}

variable "pipeline_schedule" {
  description = "Expressao do EventBridge Scheduler (fuso America/Sao_Paulo)."
  type        = string
  default     = "cron(0 6 * * ? *)"
}

variable "pipeline_schedule_enabled" {
  description = "Liga o agendamento diario. Desligado por padrao: cada execucao le o RDS, que pode estar parado."
  type        = bool
  default     = false
}

variable "athena_bytes_scanned_cutoff" {
  description = "Limite de bytes lidos por consulta no workgroup (minimo 10 MB). Protege contra consultas caras."
  type        = number
  default     = 104857600

  validation {
    condition     = var.athena_bytes_scanned_cutoff >= 10485760
    error_message = "O Athena exige no minimo 10 MB (10485760 bytes)."
  }
}

variable "alert_email" {
  description = "E-mail que recebe alarmes, falhas do pipeline e alertas de custo (definir em terraform.tfvars)."
  type        = string
  default     = null
}

variable "monthly_budget_usd" {
  description = "Orcamento mensal da conta em USD (alerta em 80% do real e 100% da previsao)."
  type        = number
  default     = 10
}
