# Fase 5 - Gold: modelo dimensional. Le a Silver (exceto quarentena e relatorios)
# e reescreve a Gold inteira a cada execucao.

locals {
  silver_entities = keys(jsondecode(file("${local.src_dir}/contracts/silver.json")).tables)
}

data "aws_iam_policy_document" "gold" {
  statement {
    sid       = "ReadSilverTables"
    actions   = ["s3:GetObject"]
    resources = [for e in local.silver_entities : "${local.layer_arn["silver"]}/${e}/*"]
  }

  statement {
    sid       = "ListSilver"
    actions   = ["s3:ListBucket"]
    resources = [local.bucket_arn]

    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["silver/*"]
    }
  }

  statement {
    sid       = "WriteGold"
    actions   = ["s3:PutObject"]
    resources = ["${local.layer_arn["gold"]}/*"]
  }
}

module "gold" {
  source = "../../modules/lambda_function"

  function_name = "${local.name_prefix}-gold"
  description   = "Silver -> Gold: star schema (fatos de pedidos, itens e pagamentos)"
  handler       = "pipeline.gold.handler"
  package_path  = local.lambda_package.path
  package_hash  = local.lambda_package.hash
  layers        = [var.lambda_layer_arn]
  memory_size   = 1024
  timeout       = 300
  policy_json   = data.aws_iam_policy_document.gold.json

  log_retention_days = var.log_retention_days

  environment = {
    SILVER_BUCKET = local.layer["silver"]
    GOLD_BUCKET   = local.layer["gold"]
  }
}
