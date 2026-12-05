output "address" {
  description = "Hostname do RDS."
  value       = aws_db_instance.this.address
}

output "port" {
  description = "Porta do PostgreSQL."
  value       = aws_db_instance.this.port
}

output "database_name" {
  description = "Banco do OLTP."
  value       = aws_db_instance.this.db_name
}

output "resource_id" {
  description = "ID de recurso do RDS (usado no ARN rds-db:connect da autenticacao IAM)."
  value       = aws_db_instance.this.resource_id
}

output "master_user_secret_arn" {
  description = "ARN do segredo do usuario mestre, gerenciado pelo RDS."
  value       = aws_db_instance.this.master_user_secret[0].secret_arn
}

output "security_group_id" {
  description = "Security group do RDS."
  value       = aws_security_group.this.id
}
