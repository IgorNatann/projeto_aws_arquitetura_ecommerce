# Fase 7 - Consumo: workgroup do Athena com limite de scan, tabelas do Glue
# declaradas a partir dos contratos (src/pipeline/contracts) e consultas salvas.
# As views (sql/athena/views) sao criadas por scripts/athena_views.py.

locals {
  contracts = {
    for layer in ["silver", "gold"] :
    layer => jsondecode(file("${local.src_dir}/contracts/${layer}.json"))
  }
  catalog_tables = merge([
    for layer, contract in local.contracts : {
      for name, table in contract.tables : "${layer}.${name}" => {
        layer       = layer
        name        = name
        description = table.description
        columns     = table.columns
      }
    }
  ]...)
  example_queries = fileset("${local.repo_root}/docs/queries", "*.sql")
}

resource "aws_athena_workgroup" "this" {
  name          = local.name_prefix
  description   = "Consultas sobre a Gold e a Silver (limite de scan por consulta)"
  force_destroy = true

  configuration {
    enforce_workgroup_configuration    = true
    publish_cloudwatch_metrics_enabled = true
    bytes_scanned_cutoff_per_query     = var.athena_bytes_scanned_cutoff

    engine_version {
      selected_engine_version = "AUTO"
    }

    result_configuration {
      output_location = "s3://${module.data_lake.bucket_names["athena-results"]}/results/"

      encryption_configuration {
        encryption_option = "SSE_S3"
      }
    }
  }
}

resource "aws_glue_catalog_table" "this" {
  for_each = local.catalog_tables

  name          = each.value.name
  database_name = module.data_lake.glue_database_names[each.value.layer]
  description   = each.value.description
  table_type    = "EXTERNAL_TABLE"

  parameters = {
    EXTERNAL              = "TRUE"
    classification        = "parquet"
    "parquet.compression" = "SNAPPY"
  }

  storage_descriptor {
    location      = "s3://${module.data_lake.bucket_names[each.value.layer]}/${each.value.name}/"
    input_format  = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat"
    output_format = "org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat"

    ser_de_info {
      serialization_library = "org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
    }

    dynamic "columns" {
      for_each = each.value.columns

      content {
        name    = columns.value.name
        type    = columns.value.type
        comment = columns.value.comment
      }
    }
  }
}

resource "aws_athena_named_query" "examples" {
  for_each = local.example_queries

  name        = trimsuffix(each.value, ".sql")
  description = "Consulta de exemplo (docs/queries/${each.value})"
  workgroup   = aws_athena_workgroup.this.id
  database    = module.data_lake.glue_database_names["gold"]
  query       = file("${local.repo_root}/docs/queries/${each.value}")
}
