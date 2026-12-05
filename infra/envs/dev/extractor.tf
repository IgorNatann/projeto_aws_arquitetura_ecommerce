# Fase 3 - Extractor: RDS -> Bronze (ADR 0005). Roda na VPC e entra no banco
# como etl_reader com token IAM (sem senha, sem NAT, sem endpoint).

data "aws_iam_policy_document" "extractor" {
  statement {
    sid       = "ConnectAsEtlReader"
    actions   = ["rds-db:connect"]
    resources = ["arn:aws:rds-db:${var.region}:${local.account_id}:dbuser:${module.rds.resource_id}/etl_reader"]
  }

  statement {
    sid     = "WriteRawData"
    actions = ["s3:PutObject"]
    resources = [
      "${module.data_lake.bucket_arns["bronze"]}/rds_erp_ecommerce/*",
      "${module.data_lake.bucket_arns["bronze"]}/_control/*",
    ]
  }

  statement {
    sid       = "ReadWatermarks"
    actions   = ["s3:GetObject"]
    resources = ["${module.data_lake.bucket_arns["bronze"]}/_control/*"]
  }

  # Sem ListBucket, um watermark inexistente retorna 403 em vez de 404 (NoSuchKey).
  statement {
    sid       = "ListBronze"
    actions   = ["s3:ListBucket"]
    resources = [module.data_lake.bucket_arns["bronze"]]
  }
}

module "extractor" {
  source = "../../modules/lambda_function"

  function_name = "${local.name_prefix}-extractor"
  description   = "Extrai o OLTP (RDS) para o Bronze em Parquet, com watermark incremental"
  handler       = "pipeline.extractor.handler"
  package_path  = local.lambda_package.path
  package_hash  = local.lambda_package.hash
  layers        = [var.lambda_layer_arn]
  memory_size   = 512
  timeout       = 300
  vpc_config    = local.lambda_vpc_config
  policy_json   = data.aws_iam_policy_document.extractor.json

  log_retention_days = var.log_retention_days

  environment = merge(local.db_environment, {
    DB_AUTH       = "iam"
    DB_USER       = "etl_reader"
    BRONZE_BUCKET = module.data_lake.bucket_names["bronze"]
  })
}
