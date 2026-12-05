# Rede privada, sem Internet Gateway e sem NAT Gateway (ADR 0004).
# Tudo o que sai da VPC passa por VPC Endpoints:
#   - S3: Gateway Endpoint (gratuito)
#   - Secrets Manager: Interface Endpoint opcional (cobra por hora; so para a carga do OLTP)

data "aws_availability_zones" "available" {
  state = "available"
}

locals {
  azs = slice(data.aws_availability_zones.available.names, 0, var.az_count)
}

resource "aws_vpc" "this" {
  cidr_block           = var.cidr_block
  enable_dns_support   = true
  enable_dns_hostnames = true # exigido pelo DNS privado dos Interface Endpoints

  tags = { Name = "${var.name_prefix}-vpc" }
}

# Bloqueia todo trafego no security group padrao (boa pratica; nada o usa).
resource "aws_default_security_group" "this" {
  vpc_id = aws_vpc.this.id
}

resource "aws_subnet" "private" {
  count = var.az_count

  vpc_id            = aws_vpc.this.id
  availability_zone = local.azs[count.index]
  cidr_block        = cidrsubnet(var.cidr_block, 8, count.index)

  tags = { Name = "${var.name_prefix}-private-${local.azs[count.index]}" }
}

resource "aws_route_table" "private" {
  vpc_id = aws_vpc.this.id

  tags = { Name = "${var.name_prefix}-private" }
}

resource "aws_route_table_association" "private" {
  count = var.az_count

  subnet_id      = aws_subnet.private[count.index].id
  route_table_id = aws_route_table.private.id
}

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = aws_vpc.this.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [aws_route_table.private.id]

  tags = { Name = "${var.name_prefix}-s3" }
}

# Security group das Lambdas dentro da VPC: nenhuma entrada; saida so para o
# Postgres e HTTPS dentro da VPC (endpoints) e HTTPS para o S3 (prefix list).
resource "aws_security_group" "lambda" {
  name        = "${var.name_prefix}-lambda"
  description = "Lambdas na VPC: saida para RDS, endpoints e S3"
  vpc_id      = aws_vpc.this.id

  tags = { Name = "${var.name_prefix}-lambda" }
}

resource "aws_vpc_security_group_egress_rule" "lambda_postgres" {
  security_group_id = aws_security_group.lambda.id
  description       = "PostgreSQL dentro da VPC"
  ip_protocol       = "tcp"
  from_port         = 5432
  to_port           = 5432
  cidr_ipv4         = var.cidr_block
}

resource "aws_vpc_security_group_egress_rule" "lambda_https_vpc" {
  security_group_id = aws_security_group.lambda.id
  description       = "HTTPS para Interface Endpoints"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  cidr_ipv4         = var.cidr_block
}

resource "aws_vpc_security_group_egress_rule" "lambda_https_s3" {
  security_group_id = aws_security_group.lambda.id
  description       = "HTTPS para o S3 via Gateway Endpoint"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  prefix_list_id    = aws_vpc_endpoint.s3.prefix_list_id
}

resource "aws_security_group" "endpoints" {
  count = var.enable_secretsmanager_endpoint ? 1 : 0

  name        = "${var.name_prefix}-endpoints"
  description = "Interface Endpoints: HTTPS a partir das Lambdas"
  vpc_id      = aws_vpc.this.id

  tags = { Name = "${var.name_prefix}-endpoints" }
}

resource "aws_vpc_security_group_ingress_rule" "endpoints_https" {
  count = var.enable_secretsmanager_endpoint ? 1 : 0

  security_group_id            = aws_security_group.endpoints[0].id
  description                  = "HTTPS a partir das Lambdas"
  ip_protocol                  = "tcp"
  from_port                    = 443
  to_port                      = 443
  referenced_security_group_id = aws_security_group.lambda.id
}

# Uma unica subnet: metade do custo; a carga do OLTP e eventual e tolera uma AZ.
resource "aws_vpc_endpoint" "secretsmanager" {
  count = var.enable_secretsmanager_endpoint ? 1 : 0

  vpc_id              = aws_vpc.this.id
  service_name        = "com.amazonaws.${var.region}.secretsmanager"
  vpc_endpoint_type   = "Interface"
  private_dns_enabled = true
  subnet_ids          = [aws_subnet.private[0].id]
  security_group_ids  = [aws_security_group.endpoints[0].id]

  tags = { Name = "${var.name_prefix}-secretsmanager" }
}
