# Fase 3 - Extractor: RDS -> zona de pouso raw/ (ADR 0005 e ADR 0008). Roda na VPC
# padrao e entra no banco como etl_reader com token IAM (sem senha, sem NAT, sem
# Interface Endpoint). E a unica peca com acesso ao banco, e por isso so escreve
# no raw/: nao le nem escreve nenhuma outra camada do lake.

data "aws_iam_policy_document" "extractor" {
  statement {
    sid       = "ConnectAsEtlReader"
    actions   = ["rds-db:connect"]
    resources = ["arn:aws:rds-db:${var.region}:${local.account_id}:dbuser:${module.rds.resource_id}/etl_reader"]
  }

  statement {
    sid     = "LandRawData"
    actions = ["s3:PutObject"]
    resources = [
      "${local.layer_arn["raw"]}/rds_erp_ecommerce/*",
      "${local.layer_arn["raw"]}/_control/*",
    ]
  }

  statement {
    sid       = "ReadWatermarks"
    actions   = ["s3:GetObject"]
    resources = ["${local.layer_arn["raw"]}/_control/*"]
  }

  # Sem ListBucket, um watermark inexistente retorna 403 em vez de 404 (NoSuchKey).
  # Sem condicao de prefixo: o S3 avalia o 404 sem o contexto s3:prefix.
  statement {
    sid       = "ListDataLake"
    actions   = ["s3:ListBucket"]
    resources = [local.bucket_arn]
  }
}

module "extractor" {
  source = "../../modules/lambda_function"

  function_name = "${local.name_prefix}-extractor"
  description   = "Extrai o OLTP (RDS) para a zona de pouso raw/ em Parquet, com watermark incremental"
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
    DB_AUTH    = "iam"
    DB_USER    = "etl_reader"
    RAW_BUCKET = local.layer["raw"]
  })
}
