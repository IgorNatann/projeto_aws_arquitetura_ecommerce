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

variable "enable_secretsmanager_endpoint" {
  description = "Interface Endpoint do Secrets Manager (~USD 0,01/h), usado so pela Lambda oltp-loader. Desligue depois da carga."
  type        = bool
  default     = true
}

variable "rds_deletion_protection" {
  description = "Protecao contra destroy do RDS (desligada: o RDS e destruido fora das sessoes)."
  type        = bool
  default     = false
}

variable "force_destroy_buckets" {
  description = "Permite destruir os buckets do data lake com dados (ambiente de estudo)."
  type        = bool
  default     = true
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
  description = "Liga o agendamento diario. Desligado por padrao: o RDS e destruido fora das sessoes."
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
