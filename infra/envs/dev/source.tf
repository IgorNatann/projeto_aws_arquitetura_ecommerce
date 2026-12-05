# Fase 1 - Fonte: VPC privada, RDS PostgreSQL e a Lambda de carga do OLTP (ADR 0004).

module "network" {
  source = "../../modules/network"

  name_prefix                    = local.name_prefix
  region                         = var.region
  enable_secretsmanager_endpoint = var.enable_secretsmanager_endpoint
}

module "rds" {
  source = "../../modules/rds"

  name_prefix                = local.name_prefix
  vpc_id                     = module.network.vpc_id
  subnet_ids                 = module.network.private_subnet_ids
  allowed_security_group_ids = [module.network.lambda_security_group_id]
  deletion_protection        = var.rds_deletion_protection
}

locals {
  lambda_vpc_config = {
    subnet_ids         = module.network.private_subnet_ids
    security_group_ids = [module.network.lambda_security_group_id]
  }
  db_environment = {
    DB_HOST = module.rds.address
    DB_PORT = tostring(module.rds.port)
    DB_NAME = module.rds.database_name
  }
}

data "aws_iam_policy_document" "oltp_loader" {
  statement {
    sid       = "ReadMasterSecret"
    actions   = ["secretsmanager:GetSecretValue"]
    resources = [module.rds.master_user_secret_arn]
  }
}

module "oltp_loader" {
  source = "../../modules/lambda_function"

  function_name = "${local.name_prefix}-oltp-loader"
  description   = "Aplica sql/oltp (uma vez) e sql/aws (grants) no RDS privado"
  handler       = "pipeline.oltp_loader.handler"
  package_path  = local.lambda_package.path
  package_hash  = local.lambda_package.hash
  layers        = [var.lambda_layer_arn]
  memory_size   = 256
  timeout       = 300
  vpc_config    = local.lambda_vpc_config
  policy_json   = data.aws_iam_policy_document.oltp_loader.json

  log_retention_days = var.log_retention_days

  environment = merge(local.db_environment, {
    DB_AUTH       = "secret"
    DB_SECRET_ARN = module.rds.master_user_secret_arn
  })
}
