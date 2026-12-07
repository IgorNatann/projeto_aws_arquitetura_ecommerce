# Data lake medalhao num bucket unico, ja existente e adotado por import (ADR 0007).
# Cada camada e um prefixo:
#   raw/             zona de pouso do Extractor (Parquet) e _control/ (watermarks).
#                    Isolada: so os principals de var.raw_access_principal_arns leem
#                    ou escrevem, e ninguem apaga os arquivos (ADR 0008)
#   bronze/          dados brutos promovidos do raw/ depois de validados no contrato
#   silver/          dados limpos; _quarantine/ e _dq/ de Data Quality
#   gold/            modelo dimensional consultado pelo Athena
#   athena-results/  resultados temporarios das consultas do Athena
# Privado, criptografado (SSE-S3), somente HTTPS e com dono unico.

locals {
  layers = ["raw", "bronze", "silver", "gold"]
}

resource "aws_s3_bucket" "this" {
  bucket = var.bucket_name

  tags = var.tags

  lifecycle {
    prevent_destroy = true
  }
}

resource "aws_s3_bucket_ownership_controls" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  bucket                  = aws_s3_bucket.this.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    # Mantem o bloqueio de SSE-C que o console aplica em buckets novos.
    blocked_encryption_types = ["SSE-C"]

    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

# Sem versionamento: o Bronze e reconstruivel a partir do RDS e a Silver/Gold a
# partir do Bronze; versionar so multiplicaria o armazenamento.
resource "aws_s3_bucket_lifecycle_configuration" "this" {
  bucket = aws_s3_bucket.this.id

  rule {
    id     = "abortar-uploads-incompletos"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }
  }

  # O raw/ e o registro do que saiu do banco; depois de promovido, o Bronze e a
  # copia de trabalho. Os watermarks (raw/_control/) nunca expiram.
  rule {
    id     = "expirar-pouso-raw"
    status = "Enabled"

    filter {
      prefix = "raw/rds_erp_ecommerce/"
    }

    expiration {
      days = var.raw_retention_days
    }
  }

  rule {
    id     = "expirar-quarentena"
    status = "Enabled"

    filter {
      prefix = "silver/_quarantine/"
    }

    expiration {
      days = var.quarantine_retention_days
    }
  }

  rule {
    id     = "expirar-resultados-athena"
    status = "Enabled"

    filter {
      prefix = "athena-results/"
    }

    expiration {
      days = var.athena_results_retention_days
    }
  }
}

data "aws_iam_policy_document" "this" {
  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [aws_s3_bucket.this.arn, "${aws_s3_bucket.this.arn}/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }

  # Zona de pouso isolada: nenhum outro principal da conta (nem admin) le ou escreve
  # no raw/, mesmo com permissao IAM. O root fica de fora para recuperacao.
  statement {
    sid       = "RawOnlyForPipeline"
    effect    = "Deny"
    actions   = ["s3:GetObject", "s3:PutObject"]
    resources = ["${aws_s3_bucket.this.arn}/raw/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = concat(var.raw_access_principal_arns, ["arn:aws:iam::${var.account_id}:root"])
    }
  }

  # Arquivos de pouso sao imutaveis: so o lifecycle (servico do S3) os remove.
  statement {
    sid       = "RawLandingIsImmutable"
    effect    = "Deny"
    actions   = ["s3:DeleteObject", "s3:DeleteObjectVersion"]
    resources = ["${aws_s3_bucket.this.arn}/raw/rds_erp_ecommerce/*"]

    principals {
      type        = "*"
      identifiers = ["*"]
    }

    condition {
      test     = "ArnNotEquals"
      variable = "aws:PrincipalArn"
      values   = ["arn:aws:iam::${var.account_id}:root"]
    }
  }
}

resource "aws_s3_bucket_policy" "this" {
  bucket = aws_s3_bucket.this.id
  policy = data.aws_iam_policy_document.this.json

  depends_on = [aws_s3_bucket_public_access_block.this]
}

# Catalogo: um database por camada consultavel. As tabelas sao declaradas a partir
# dos contratos em src/pipeline/contracts (athena.tf).
resource "aws_glue_catalog_database" "this" {
  for_each = toset(["silver", "gold"])

  name        = "${replace(var.name_prefix, "-", "_")}_${each.key}"
  description = "Camada ${each.key} do data lake (s3://${var.bucket_name}/${each.key}/)"
}
