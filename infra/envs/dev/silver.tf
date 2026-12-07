# Fase 4 - Silver: limpeza, Data Quality e quarentena. Roda fora da VPC (nao
# acessa o RDS): le o Bronze e escreve so na Silver.

data "aws_iam_policy_document" "silver" {
  statement {
    sid       = "ReadBronzeData"
    actions   = ["s3:GetObject"]
    resources = ["${local.layer_arn["bronze"]}/rds_erp_ecommerce/*"]
  }

  statement {
    sid       = "ListLayers"
    actions   = ["s3:ListBucket"]
    resources = [local.bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["bronze/rds_erp_ecommerce/*", "silver/*"]
    }
  }

  statement {
    sid       = "ReadWriteSilver"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${local.layer_arn["silver"]}/*"]
  }
}

module "silver" {
  source = "../../modules/lambda_function"

  function_name = "${local.name_prefix}-silver"
  description   = "Bronze -> Silver: limpeza, tipagem, deduplicacao e Data Quality"
  handler       = "pipeline.silver.handler"
  package_path  = local.lambda_package.path
  package_hash  = local.lambda_package.hash
  layers        = [var.lambda_layer_arn]
  memory_size   = 1024
  timeout       = 300
  policy_json   = data.aws_iam_policy_document.silver.json

  log_retention_days = var.log_retention_days

  environment = {
    BRONZE_BUCKET           = local.layer["bronze"]
    SILVER_BUCKET           = local.layer["silver"]
    DQ_MAX_QUARANTINE_RATIO = tostring(var.dq_max_quarantine_ratio)
  }
}
