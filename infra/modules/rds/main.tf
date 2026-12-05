# RDS PostgreSQL de origem (OLTP), privado e criptografado.
# Senha do usuario mestre gerenciada pelo proprio RDS no Secrets Manager (nunca
# passa pelo Terraform nem pelo state); o Extractor entra por IAM (sem senha).

resource "aws_db_subnet_group" "this" {
  name        = "${var.name_prefix}-oltp"
  description = "Subnets privadas do OLTP"
  subnet_ids  = var.subnet_ids
}

resource "aws_security_group" "this" {
  name        = "${var.name_prefix}-oltp"
  description = "RDS OLTP: PostgreSQL apenas a partir das Lambdas"
  vpc_id      = var.vpc_id

  tags = { Name = "${var.name_prefix}-oltp" }
}

# count (e nao for_each): os IDs dos security groups so sao conhecidos apos o apply.
resource "aws_vpc_security_group_ingress_rule" "postgres" {
  count = length(var.allowed_security_group_ids)

  security_group_id            = aws_security_group.this.id
  description                  = "PostgreSQL a partir das Lambdas"
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
  referenced_security_group_id = var.allowed_security_group_ids[count.index]
}

resource "aws_db_parameter_group" "this" {
  name        = "${var.name_prefix}-oltp-pg${var.engine_major_version}"
  family      = "postgres${var.engine_major_version}"
  description = "OLTP: TLS obrigatorio e log de conexoes"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }

  parameter {
    name  = "log_connections"
    value = "1"
  }

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_db_instance" "this" {
  identifier     = "${var.name_prefix}-oltp"
  engine         = "postgres"
  engine_version = var.engine_major_version
  instance_class = var.instance_class

  db_name                             = var.database_name
  username                            = var.master_username
  manage_master_user_password         = true
  iam_database_authentication_enabled = true

  allocated_storage     = var.allocated_storage_gb
  max_allocated_storage = 0
  storage_type          = "gp3"
  storage_encrypted     = true

  db_subnet_group_name   = aws_db_subnet_group.this.name
  vpc_security_group_ids = [aws_security_group.this.id]
  parameter_group_name   = aws_db_parameter_group.this.name
  publicly_accessible    = false
  multi_az               = false
  ca_cert_identifier     = "rds-ca-rsa2048-g1"

  backup_retention_period    = var.backup_retention_days
  auto_minor_version_upgrade = true
  apply_immediately          = true
  copy_tags_to_snapshot      = true

  # Ambiente de estudo destruido fora das sessoes (custo por hora).
  deletion_protection      = var.deletion_protection
  skip_final_snapshot      = true
  delete_automated_backups = true

  performance_insights_enabled    = false
  enabled_cloudwatch_logs_exports = ["postgresql"]
}
