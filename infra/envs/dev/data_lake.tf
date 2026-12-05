# Fase 2 - Data lake: buckets por camada e databases no Glue.
# O acesso e concedido por funcao (menor privilegio), nos arquivos de cada fase:
# cada Lambda le apenas a camada anterior e escreve apenas na sua.

module "data_lake" {
  source = "../../modules/data_lake"

  name_prefix   = local.name_prefix
  account_id    = local.account_id
  force_destroy = var.force_destroy_buckets
}
