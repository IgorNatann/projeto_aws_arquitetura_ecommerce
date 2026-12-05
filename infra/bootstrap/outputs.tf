output "state_bucket" {
  description = "Bucket do state remoto (use em infra/envs/<env>/backend.hcl)."
  value       = aws_s3_bucket.state.bucket
}

output "backend_hcl" {
  description = "Conteudo pronto para infra/envs/dev/backend.hcl."
  value       = <<-EOT
    bucket       = "${aws_s3_bucket.state.bucket}"
    key          = "envs/dev/terraform.tfstate"
    region       = "${var.region}"
    encrypt      = true
    use_lockfile = true
  EOT
}

output "github_plan_role_arn" {
  description = "Role do terraform plan no CI (variavel AWS_PLAN_ROLE_ARN do repositorio)."
  value       = aws_iam_role.github_plan.arn
}

output "github_deploy_role_arn" {
  description = "Role do deploy no CI (variavel AWS_DEPLOY_ROLE_ARN do environment dev)."
  value       = aws_iam_role.github_deploy.arn
}
