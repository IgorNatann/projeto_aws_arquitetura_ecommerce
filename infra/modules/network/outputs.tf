output "vpc_id" {
  description = "ID da VPC."
  value       = data.aws_vpc.this.id
}

output "subnet_ids" {
  description = "Subnets da VPC (as Lambdas que acessam o RDS rodam nelas, sem IP publico)."
  value       = sort(data.aws_subnets.this.ids)
}

output "lambda_security_group_id" {
  description = "Security group das Lambdas que rodam na VPC."
  value       = aws_security_group.lambda.id
}

output "s3_gateway_endpoint_id" {
  description = "ID do Gateway Endpoint do S3."
  value       = aws_vpc_endpoint.s3.id
}
