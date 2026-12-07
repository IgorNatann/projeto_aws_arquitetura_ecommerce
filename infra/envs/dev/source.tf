# Fase 1 - Fonte: o RDS PostgreSQL existente (criado no console e adotado por
# import, ADR 0007) e a rede das Lambdas que falam com ele, na VPC padrao.
# A carga do OLTP e feita da maquina de desenvolvimento (scripts/apply_oltp.py),
# com o IP liberado por scripts/rds_acesso_ip.py.

module "network" {
  source = "../../modules/network"

  name_prefix = local.name_prefix
  region      = var.region
}

module "rds" {
  source = "../../modules/rds"

  identifier                 = var.rds_identifier
  vpc_id                     = module.network.vpc_id
  db_subnet_group_name       = var.rds_db_subnet_group_name
  security_group_description = var.rds_security_group_description
  master_username            = var.rds_master_username
  allowed_security_group_ids = [module.network.lambda_security_group_id]
  deletion_protection        = var.rds_deletion_protection

  tags = { projeto = "pipeline_aws" }
}

locals {
  lambda_vpc_config = {
    subnet_ids         = module.network.subnet_ids
    security_group_ids = [module.network.lambda_security_group_id]
  }
  db_environment = {
    DB_HOST = module.rds.address
    DB_PORT = tostring(module.rds.port)
    DB_NAME = var.oltp_database_name
  }
}
