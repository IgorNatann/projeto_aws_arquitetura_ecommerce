# Recursos criados no console antes do Terraform, adotados sem recriar (ADR 0007).
# Depois do primeiro apply que importa estes recursos, os blocos viram no-op e
# podem ser removidos.

import {
  to = module.rds.aws_db_instance.this
  id = var.rds_identifier
}

import {
  to = module.rds.aws_security_group.this
  id = var.rds_security_group_id
}

import {
  to = module.data_lake.aws_s3_bucket.this
  id = var.data_lake_bucket
}
