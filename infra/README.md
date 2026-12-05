# Infraestrutura (Terraform)

Toda a infraestrutura da plataforma é código ([ADR 0001](../docs/adr/0001-terraform-como-iac.md)). Nada é criado à mão no console.

```
infra/
├── bootstrap/     # bucket do state remoto (state local, aplicado uma única vez)
├── modules/       # módulos reutilizáveis
└── envs/dev/      # ambiente dev: compõe os módulos (state remoto em S3)
```

## Pré-requisitos

- Terraform >= 1.10 (lockfile nativo do S3) e TFLint: `winget install Hashicorp.Terraform TerraformLinters.tflint`
- Credenciais da AWS no shell (por exemplo `aws configure sso` e `$env:AWS_PROFILE = "<perfil>"`). Nunca versione chaves.

## 1. Bootstrap do state (uma vez por conta)

Cria o bucket `ecom-dp-tfstate-<conta>-us-east-2`: versionado, criptografado (SSE-S3), sem acesso público, só HTTPS e com `prevent_destroy`.

```powershell
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap apply
terraform -chdir=infra/bootstrap output -raw backend_hcl | Out-File -Encoding ascii infra/envs/dev/backend.hcl
```

O state do bootstrap fica local (`infra/bootstrap/terraform.tfstate`, ignorado pelo git). Se ele se perder, o bucket pode ser reimportado com `terraform import aws_s3_bucket.state <nome-do-bucket>`.

O lock do state usa o lockfile nativo do S3 (`use_lockfile = true`), sem DynamoDB.

## 2. Ambiente dev

```powershell
terraform -chdir=infra/envs/dev init -backend-config=backend.hcl
terraform -chdir=infra/envs/dev plan
terraform -chdir=infra/envs/dev apply
```

## Recursos do ambiente dev

| Arquivo | Recursos | Custo |
|---|---|---|
| `source.tf` | VPC privada (2 AZs, sem IGW/NAT), S3 Gateway Endpoint, Interface Endpoint do Secrets Manager, RDS PostgreSQL 16 `db.t4g.micro`, Lambda `oltp-loader` | RDS e endpoint cobram por hora |
| `package.tf` | Zip único com `src/pipeline`, `sql/oltp`, `sql/aws` e a CA do RDS (`.build/`, ignorado) | — |

Rede e credenciais: [ADR 0004](../docs/adr/0004-rede-e-credenciais-do-rds.md).

### Carga do OLTP no RDS

O RDS é privado; a carga roda numa Lambda dentro da VPC, com os mesmos scripts do Docker:

```powershell
aws lambda invoke --function-name ecom-dp-dev-oltp-loader out.json; Get-Content out.json
```

A primeira invocação aplica `sql/oltp/` e `sql/aws/` (usuário `etl_reader` do Extractor); as seguintes só reaplicam `sql/aws/`. Depois da carga, o Interface Endpoint do Secrets Manager pode ser desligado com `-var enable_secretsmanager_endpoint=false`.

### Fim da sessão

O RDS cobra por hora. Para destruir tudo (o bucket do state fica, pois está em `infra/bootstrap`):

```powershell
terraform -chdir=infra/envs/dev destroy
```

## Validação local (sem AWS)

O pre-commit roda `terraform fmt`, `terraform validate` (com `init -backend=false`) e `tflint` em todos os diretórios com `.tf`. Antes do primeiro uso, baixe o plugin AWS do TFLint:

```powershell
tflint --init
uv run pre-commit run --all-files
```

Os `.terraform.lock.hcl` são versionados com hashes para Linux, Windows e macOS (arm64). Para atualizar um provider:

```powershell
terraform -chdir=infra/envs/dev init -upgrade -backend=false
terraform -chdir=infra/envs/dev providers lock -platform=linux_amd64 -platform=windows_amd64 -platform=darwin_arm64
```
