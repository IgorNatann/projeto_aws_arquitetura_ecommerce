output "bucket_name" {
  description = "Bucket do data lake."
  value       = aws_s3_bucket.this.bucket
}

output "bucket_arn" {
  description = "ARN do bucket do data lake."
  value       = aws_s3_bucket.this.arn
}

output "layer_locations" {
  description = "Local de cada camada no formato bucket/prefixo (o que as Lambdas recebem)."
  value       = { for l in local.layers : l => "${aws_s3_bucket.this.bucket}/${l}" }
}

output "layer_arns" {
  description = "ARN do prefixo de cada camada (sem /* no fim), para as policies."
  value       = { for l in local.layers : l => "${aws_s3_bucket.this.arn}/${l}" }
}

output "athena_results_location" {
  description = "Prefixo de resultados do Athena."
  value       = "s3://${aws_s3_bucket.this.bucket}/athena-results/"
}

output "glue_database_names" {
  description = "Databases do Glue por camada (silver, gold)."
  value       = { for k, d in aws_glue_catalog_database.this : k => d.name }
}

output "glue_database_arns" {
  description = "ARNs dos databases do Glue por camada."
  value       = { for k, d in aws_glue_catalog_database.this : k => d.arn }
}
