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
