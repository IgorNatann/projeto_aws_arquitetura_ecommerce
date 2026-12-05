output "function_name" {
  description = "Nome da funcao."
  value       = aws_lambda_function.this.function_name
}

output "function_arn" {
  description = "ARN da funcao."
  value       = aws_lambda_function.this.arn
}

output "role_arn" {
  description = "ARN da role de execucao."
  value       = aws_iam_role.this.arn
}

output "role_name" {
  description = "Nome da role de execucao."
  value       = aws_iam_role.this.name
}

output "log_group_name" {
  description = "Log group da funcao."
  value       = aws_cloudwatch_log_group.this.name
}
