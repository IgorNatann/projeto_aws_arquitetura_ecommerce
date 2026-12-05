output "account_id" {
  description = "Conta AWS em que o ambiente foi aplicado."
  value       = local.account_id
}

output "name_prefix" {
  description = "Prefixo usado nos nomes dos recursos."
  value       = local.name_prefix
}
