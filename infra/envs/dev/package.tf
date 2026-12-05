# Pacote unico com todo o codigo das Lambdas (src/pipeline), os SQL da carga e a
# CA do RDS. Cada funcao usa um handler diferente do mesmo zip. Dependencias
# pesadas (pandas, pyarrow, pg8000) vem da layer gerenciada AWS SDK for pandas.

locals {
  repo_root = "${path.module}/../../.."
  src_dir   = "${local.repo_root}/src/pipeline"
  sql_dir   = "${local.repo_root}/sql"

  package_files = {
    for f in fileset(local.src_dir, "**/*.{py,json}") :
    "pipeline/${f}" => "${local.src_dir}/${f}"
    if !strcontains(f, "__pycache__")
  }
  sql_files = {
    for f in fileset(local.sql_dir, "{oltp,aws}/*.sql") :
    "pipeline/sql/${f}" => "${local.sql_dir}/${f}"
  }
}

# Cadeia de certificados do RDS para verificar o TLS (sslmode verify-full).
data "http" "rds_ca_bundle" {
  url = "https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem"
}

data "archive_file" "pipeline" {
  type        = "zip"
  output_path = "${path.module}/.build/pipeline.zip"

  dynamic "source" {
    for_each = merge(local.package_files, local.sql_files)

    content {
      filename = source.key
      content  = file(source.value)
    }
  }

  source {
    filename = "pipeline/certs/rds-global-bundle.pem"
    content  = data.http.rds_ca_bundle.response_body
  }
}

locals {
  lambda_package = {
    path = data.archive_file.pipeline.output_path
    hash = data.archive_file.pipeline.output_base64sha256
  }
}
