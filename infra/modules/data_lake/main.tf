# Data lake em camadas (medalhao) + bucket de resultados do Athena e databases no Glue.
# Todos os buckets: privados, criptografados (SSE-S3), somente HTTPS e com dono unico.

locals {
  buckets = {
    bronze = {
      versioning         = true
      noncurrent_days    = 30
      expire_days        = null
      expire_prefix      = null
      expire_prefix_days = null
      description        = "Dados brutos extraidos do RDS (Parquet, particionado por data de ingestao)"
    }
    silver = {
      versioning         = true
      noncurrent_days    = 7
      expire_days        = null
      expire_prefix      = "_quarantine/"
      expire_prefix_days = 90
      description        = "Dados limpos e validados; quarentena e metricas de Data Quality"
    }
    gold = {
      versioning         = true
      noncurrent_days    = 7
      expire_days        = null
      expire_prefix      = null
      expire_prefix_days = null
      description        = "Modelo dimensional (fatos e dimensoes) para o Athena"
    }
    athena-results = {
      versioning         = false
      noncurrent_days    = null
      expire_days        = var.athena_results_retention_days
      expire_prefix      = null
      expire_prefix_days = null
      description        = "Resultados das consultas do Athena (temporarios)"
    }
  }
}

resource "aws_s3_bucket" "this" {
  for_each = local.buckets

  bucket        = "${var.name_prefix}-${each.key}-${var.account_id}"
  force_destroy = var.force_destroy

  tags = {
    Layer       = each.key
    Description = each.value.description
  }
}

resource "aws_s3_bucket_ownership_controls" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_public_access_block" "this" {
  for_each = aws_s3_bucket.this

  bucket                  = each.value.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "this" {
  for_each = { for k, v in local.buckets : k => v if v.versioning }

  bucket = aws_s3_bucket.this[each.key].id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "this" {
  for_each = local.buckets

  bucket = aws_s3_bucket.this[each.key].id

  rule {
    id     = "limpeza-basica"
    status = "Enabled"

    filter {}

    abort_incomplete_multipart_upload {
      days_after_initiation = 7
    }

    dynamic "noncurrent_version_expiration" {
      for_each = each.value.noncurrent_days == null ? [] : [each.value.noncurrent_days]

      content {
        noncurrent_days = noncurrent_version_expiration.value
      }
    }

    dynamic "expiration" {
      for_each = each.value.expire_days == null ? [] : [each.value.expire_days]

      content {
        days = expiration.value
      }
    }
  }

  dynamic "rule" {
    for_each = each.value.expire_prefix == null ? [] : [each.value]

    content {
      id     = "expirar-${trim(rule.value.expire_prefix, "_/")}"
      status = "Enabled"

      filter {
        prefix = rule.value.expire_prefix
      }

      expiration {
        days = rule.value.expire_prefix_days
      }
    }
  }

  depends_on = [aws_s3_bucket_versioning.this]
}

data "aws_iam_policy_document" "tls_only" {
  for_each = aws_s3_bucket.this

  statement {
    sid       = "DenyInsecureTransport"
    effect    = "Deny"
    actions   = ["s3:*"]
    resources = [each.value.arn, "${each.value.arn}/*"]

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
}

resource "aws_s3_bucket_policy" "this" {
  for_each = aws_s3_bucket.this

  bucket = each.value.id
  policy = data.aws_iam_policy_document.tls_only[each.key].json

  depends_on = [aws_s3_bucket_public_access_block.this]
}

# Catalogo: um database por camada consultavel. As tabelas sao declaradas a partir
# dos contratos em src/pipeline/contracts (Fase 7).
resource "aws_glue_catalog_database" "this" {
  for_each = toset(["silver", "gold"])

  name        = "${replace(var.name_prefix, "-", "_")}_${each.key}"
  description = "Camada ${each.key} do data lake"
}
