# Rede das Lambdas que falam com o RDS, dentro da VPC padrao da conta, onde o RDS
# ja existe (ADR 0007). Sem NAT Gateway e sem Interface Endpoints (cobram por hora):
#   - RDS: acesso privado pela VPC (security group do RDS libera o SG das Lambdas)
#   - S3: Gateway Endpoint (gratuito) na tabela de rotas principal
# A VPC, as subnets e a tabela de rotas sao da AWS (padrao) e so sao lidas aqui.

data "aws_vpc" "this" {
  default = var.vpc_id == null
  id      = var.vpc_id
}

data "aws_subnets" "this" {
  filter {
    name   = "vpc-id"
    values = [data.aws_vpc.this.id]
  }
}

data "aws_route_table" "main" {
  vpc_id = data.aws_vpc.this.id

  filter {
    name   = "association.main"
    values = ["true"]
  }
}

resource "aws_vpc_endpoint" "s3" {
  vpc_id            = data.aws_vpc.this.id
  service_name      = "com.amazonaws.${var.region}.s3"
  vpc_endpoint_type = "Gateway"
  route_table_ids   = [data.aws_route_table.main.id]

  tags = { Name = "${var.name_prefix}-s3" }
}

# Security group das Lambdas na VPC: nenhuma entrada; saida so para o Postgres
# dentro da VPC e HTTPS para o S3 (prefix list do Gateway Endpoint).
resource "aws_security_group" "lambda" {
  name        = "${var.name_prefix}-lambda"
  description = "Lambdas na VPC: saida para o RDS e para o S3"
  vpc_id      = data.aws_vpc.this.id

  tags = { Name = "${var.name_prefix}-lambda" }
}

resource "aws_vpc_security_group_egress_rule" "lambda_postgres" {
  security_group_id = aws_security_group.lambda.id
  description       = "PostgreSQL dentro da VPC"
  ip_protocol       = "tcp"
  from_port         = 5432
  to_port           = 5432
  cidr_ipv4         = data.aws_vpc.this.cidr_block
}

resource "aws_vpc_security_group_egress_rule" "lambda_https_s3" {
  security_group_id = aws_security_group.lambda.id
  description       = "HTTPS para o S3 via Gateway Endpoint"
  ip_protocol       = "tcp"
  from_port         = 443
  to_port           = 443
  prefix_list_id    = aws_vpc_endpoint.s3.prefix_list_id
}
