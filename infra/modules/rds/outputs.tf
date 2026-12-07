output "address" {
  description = "Hostname do RDS."
  value       = aws_db_instance.this.address
}

output "port" {
  description = "Porta do PostgreSQL."
  value       = aws_db_instance.this.port
}

output "resource_id" {
  description = "ID de recurso do RDS (usado no ARN rds-db:connect da autenticacao IAM)."
  value       = aws_db_instance.this.resource_id
}

output "identifier" {
  description = "Identificador da instancia."
  value       = aws_db_instance.this.identifier
}

output "security_group_id" {
  description = "Security group dedicado do RDS."
  value       = aws_security_group.this.id
}
