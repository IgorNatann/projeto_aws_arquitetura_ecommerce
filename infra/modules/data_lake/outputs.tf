output "bucket_names" {
  description = "Nome de cada bucket, por camada (bronze, silver, gold, athena-results)."
  value       = { for k, b in aws_s3_bucket.this : k => b.bucket }
}

output "bucket_arns" {
  description = "ARN de cada bucket, por camada."
  value       = { for k, b in aws_s3_bucket.this : k => b.arn }
}

output "glue_database_names" {
  description = "Databases do Glue por camada (silver, gold)."
  value       = { for k, d in aws_glue_catalog_database.this : k => d.name }
}

output "glue_database_arns" {
  description = "ARNs dos databases do Glue por camada."
  value       = { for k, d in aws_glue_catalog_database.this : k => d.arn }
}
