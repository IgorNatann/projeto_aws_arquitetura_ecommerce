output "vpc_id" {
  description = "ID da VPC."
  value       = aws_vpc.this.id
}

output "private_subnet_ids" {
  description = "Subnets privadas (RDS e Lambdas)."
  value       = aws_subnet.private[*].id
}

output "lambda_security_group_id" {
  description = "Security group das Lambdas que rodam na VPC."
  value       = aws_security_group.lambda.id
}

output "s3_gateway_endpoint_id" {
  description = "ID do Gateway Endpoint do S3."
  value       = aws_vpc_endpoint.s3.id
}
