output "account_id" {
  description = "Conta AWS em que o ambiente foi aplicado."
  value       = local.account_id
}

output "name_prefix" {
  description = "Prefixo usado nos nomes dos recursos."
  value       = local.name_prefix
}

output "rds_address" {
  description = "Hostname do RDS (PGHOST do .env)."
  value       = module.rds.address
}

output "rds_security_group_id" {
  description = "Security group do RDS (regras admin:<nome> via scripts/rds_acesso_ip.py)."
  value       = module.rds.security_group_id
}

output "data_lake_bucket" {
  description = "Bucket do data lake."
  value       = module.data_lake.bucket_name
}

output "data_lake_layers" {
  description = "Local de cada camada (bucket/prefixo)."
  value       = module.data_lake.layer_locations
}

output "glue_databases" {
  description = "Databases do Glue por camada."
  value       = module.data_lake.glue_database_names
}

output "extractor_function" {
  description = "Lambda Extractor (RDS -> raw)."
  value       = module.extractor.function_name
}

output "bronze_function" {
  description = "Lambda Bronze (raw -> Bronze, valida o contrato)."
  value       = module.bronze.function_name
}

output "silver_function" {
  description = "Lambda Silver (Bronze -> Silver)."
  value       = module.silver.function_name
}

output "gold_function" {
  description = "Lambda Gold (Silver -> Gold)."
  value       = module.gold.function_name
}

output "state_machine_arn" {
  description = "Step Functions do pipeline: aws stepfunctions start-execution --state-machine-arn <valor>"
  value       = aws_sfn_state_machine.pipeline.arn
}

output "alerts_topic_arn" {
  description = "Topico SNS de alertas."
  value       = aws_sns_topic.alerts.arn
}

output "athena_workgroup" {
  description = "Workgroup do Athena (use em scripts/athena_views.py)."
  value       = aws_athena_workgroup.this.name
}

output "dashboard_url" {
  description = "Dashboard do pipeline no CloudWatch."
  value       = "https://${var.region}.console.aws.amazon.com/cloudwatch/home?region=${var.region}#dashboards/dashboard/${aws_cloudwatch_dashboard.pipeline.dashboard_name}"
}
