variable "function_name" {
  description = "Nome da funcao (tambem prefixa a role e o log group)."
  type        = string
}

variable "description" {
  description = "Descricao da funcao."
  type        = string
  default     = ""
}

variable "handler" {
  description = "Handler no pacote, por exemplo pipeline.extractor.handler."
  type        = string
}

variable "package_path" {
  description = "Caminho do .zip com o codigo."
  type        = string
}

variable "package_hash" {
  description = "Hash base64 SHA256 do pacote (redeploy quando o codigo muda)."
  type        = string
}

variable "architecture" {
  description = "Arquitetura da funcao (arm64 e mais barata)."
  type        = string
  default     = "arm64"
}

variable "layers" {
  description = "ARNs de layers (por exemplo, AWS SDK for pandas)."
  type        = list(string)
  default     = []
}

variable "memory_size" {
  description = "Memoria em MB."
  type        = number
  default     = 512
}

variable "timeout" {
  description = "Timeout em segundos."
  type        = number
  default     = 120
}

variable "environment" {
  description = "Variaveis de ambiente (nunca segredos)."
  type        = map(string)
  default     = {}
}

# Obrigatoria (sem default): o JSON so e conhecido no apply, entao nao da para
# decidir por "count = null ? 0 : 1" no plan.
variable "policy_json" {
  description = "Policy IAM da funcao (alem da escrita no proprio log group)."
  type        = string
}

variable "vpc_config" {
  description = "Subnets e security groups, se a funcao precisar rodar na VPC."
  type = object({
    subnet_ids         = list(string)
    security_group_ids = list(string)
  })
  default = null
}

variable "log_retention_days" {
  description = "Retencao do log group."
  type        = number
  default     = 14
}
