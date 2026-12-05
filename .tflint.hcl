# TFLint: regras do Terraform (preset recomendado) e do provider AWS.
# Antes do primeiro uso (baixa o plugin): tflint --init
config {
  call_module_type = "local"
}

plugin "terraform" {
  enabled = true
  preset  = "recommended"
}

plugin "aws" {
  enabled = true
  version = "0.44.0"
  source  = "github.com/terraform-linters/tflint-ruleset-aws"
}
