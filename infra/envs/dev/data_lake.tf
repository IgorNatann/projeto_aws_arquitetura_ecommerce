# Fase 2 - Data lake: o bucket existente (um prefixo por camada, com a zona de
# pouso raw/ isolada) e os databases do Glue. O acesso e concedido por funcao
# (menor privilegio), nos arquivos de cada fase: cada Lambda le apenas a camada
# anterior e escreve apenas na sua.

module "data_lake" {
  source = "../../modules/data_lake"

  name_prefix = local.name_prefix
  bucket_name = var.data_lake_bucket
  account_id  = local.account_id

  # Zona de pouso: so o Extractor (escreve) e a Bronze (le) tocam o raw/ (ADR 0008).
  raw_access_principal_arns = [module.extractor.role_arn, module.bronze.role_arn]

  tags = { projeto = "datalake" }
}

locals {
  bucket_arn = module.data_lake.bucket_arn
  layer      = module.data_lake.layer_locations
  layer_arn  = module.data_lake.layer_arns
}
