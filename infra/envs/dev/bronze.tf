# Fase 3b - Bronze: promove raw/ -> bronze/ so os arquivos que passam no contrato
# (src/pipeline/contracts/bronze.json) (ADR 0008). Roda fora da VPC (nao acessa o
# RDS). E a unica funcao que le o raw/, e o le so por chave (sem ListBucket).

data "aws_iam_policy_document" "bronze" {
  statement {
    sid       = "ReadLandedData"
    actions   = ["s3:GetObject"]
    resources = ["${local.layer_arn["raw"]}/rds_erp_ecommerce/*"]
  }

  statement {
    sid       = "WriteBronze"
    actions   = ["s3:PutObject"]
    resources = ["${local.layer_arn["bronze"]}/rds_erp_ecommerce/*"]
  }
}

module "bronze" {
  source = "../../modules/lambda_function"

  function_name = "${local.name_prefix}-bronze"
  description   = "raw -> Bronze: valida schema, linhas e chave contra o contrato e promove"
  handler       = "pipeline.bronze.handler"
  package_path  = local.lambda_package.path
  package_hash  = local.lambda_package.hash
  layers        = [var.lambda_layer_arn]
  memory_size   = 512
  timeout       = 300
  policy_json   = data.aws_iam_policy_document.bronze.json

  log_retention_days = var.log_retention_days

  environment = {
    RAW_BUCKET    = local.layer["raw"]
    BRONZE_BUCKET = local.layer["bronze"]
  }
}
