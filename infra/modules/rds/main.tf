# RDS PostgreSQL de origem (OLTP). A instancia foi criada no console antes do
# Terraform e e adotada por import (ADR 0007): os atributos abaixo espelham a
# instancia real, porque mudar identificador, usuario mestre, subnet group ou
# banco inicial recriaria o RDS (perda de dados).
#
# Acesso:
#   - Lambdas (Extractor): pela VPC, regra abaixo, com autenticacao IAM (sem senha)
#   - Maquinas de desenvolvimento (DBeaver, apply_oltp.py): regras "admin:<nome>"
#     criadas por scripts/rds_acesso_ip.py, fora do Terraform. Este security group
#     nao declara blocos ingress/egress inline, entao o Terraform nao as remove.

resource "aws_security_group" "this" {
  name        = var.identifier
  description = var.security_group_description
  vpc_id      = var.vpc_id

  tags = var.tags
}

resource "aws_vpc_security_group_ingress_rule" "from_security_groups" {
  count = length(var.allowed_security_group_ids)

  security_group_id            = aws_security_group.this.id
  description                  = "PostgreSQL a partir das Lambdas"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = var.allowed_security_group_ids[count.index]
}

resource "aws_db_instance" "this" {
  identifier     = var.identifier
  engine         = "postgres"
  engine_version = var.engine_version
  instance_class = var.instance_class

  # Usuario mestre definido na criacao; a senha nao e gerenciada pelo Terraform
  # (nao fica no state). Troca de senha: console ou `aws rds modify-db-instance`.
  username                            = var.master_username
  iam_database_authentication_enabled = true

  # Free plan: 20 GB e sem autoescala de armazenamento (o padrao do console era 1000 GB).
  allocated_storage     = var.allocated_storage_gb
  max_allocated_storage = 0
  storage_type          = var.storage_type
  storage_encrypted     = true

  db_subnet_group_name   = var.db_subnet_group_name
  vpc_security_group_ids = [aws_security_group.this.id]
  # Parameter group padrao de proposito: ja traz rds.force_ssl = 1 no PostgreSQL 15+
  # e trocar exigiria reboot. Um grupo proprio so quando precisar mudar parametro.
  # tflint-ignore: aws_db_instance_default_parameter_group
  parameter_group_name = "default.postgres${split(".", var.engine_version)[0]}"
  publicly_accessible  = var.publicly_accessible
  multi_az             = false
  ca_cert_identifier   = "rds-ca-rsa2048-g1"

  backup_retention_period    = var.backup_retention_days
  auto_minor_version_upgrade = true
  apply_immediately          = true
  copy_tags_to_snapshot      = true

  # O banco guarda dados reais do projeto e nao e destruido entre as sessoes.
  deletion_protection       = var.deletion_protection
  skip_final_snapshot       = false
  final_snapshot_identifier = "${var.identifier}-final"
  delete_automated_backups  = true

  performance_insights_enabled = false
  monitoring_interval          = 0

  tags = var.tags

  lifecycle {
    # A senha mestre nao e declarada aqui; o engine_version minor sobe sozinho
    # (auto_minor_version_upgrade) e nao deve gerar drift.
    ignore_changes = [password, engine_version]
  }
}
