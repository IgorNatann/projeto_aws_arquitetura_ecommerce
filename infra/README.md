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
| `data_lake.tf` | Buckets `bronze`, `silver`, `gold` e `athena-results` (privados, SSE-S3, só HTTPS, lifecycle) e databases `silver`/`gold` no Glue | Por uso (centavos) |
| `extractor.tf`, `silver.tf`, `gold.tf` | Lambdas do pipeline (arm64, layer AWS SDK for pandas), cada uma com a sua role | Por invocação (Free Tier) |
| `orchestration.tf` | Step Functions `ecom-dp-dev-pipeline`, EventBridge Scheduler (desligado por padrão) e tópico SNS de alertas | Por transição (Free Tier) |
| `observability.tf` | Alarmes (erros das Lambdas, falhas do Step Functions, Data Quality), assinatura de e-mail no SNS, dashboard e budget mensal ([detalhes](../docs/observabilidade.md)) | Alarmes e dashboard no Free Tier |
| `athena.tf` | Workgroup com limite de 100 MB por consulta, tabelas Silver e Gold no Glue (geradas dos contratos JSON) e consultas salvas de `docs/queries/` | Por TB lido (mínimo 10 MB/consulta) |

### Pipeline

```
Extrair ──► Silver ──► AvaliarDataQuality ──► Gold ──► Sucesso
   │           │              │ FAIL            │
   └───────────┴──► NotificarFalha (SNS) ──► Falha
                              └──► NotificarFalhaDQ (SNS) ──► FalhaDataQuality
```

Cada tarefa tem retry para erros transitórios do Lambda (3 tentativas, backoff exponencial) e mais uma tentativa para qualquer erro. O `run_id` de todas as camadas é o nome da execução.

```powershell
$sm = terraform -chdir=infra/envs/dev output -raw state_machine_arn
aws stepfunctions start-execution --state-machine-arn $sm
```

O agendamento diário (`cron(0 6 * * ? *)`, horário de Brasília) começa desligado porque o RDS só existe durante as sessões. Para ligar: `-var pipeline_schedule_enabled=true`.

### Data lake

| Bucket | Versionamento | Lifecycle |
|---|---|---|
| `ecom-dp-dev-bronze-<conta>` | Sim (versões antigas expiram em 30 dias) | Multipart incompleto: 7 dias |
| `ecom-dp-dev-silver-<conta>` | Sim (7 dias) | `_quarantine/` expira em 90 dias |
| `ecom-dp-dev-gold-<conta>` | Sim (7 dias) | — |
| `ecom-dp-dev-athena-results-<conta>` | Não | Objetos expiram em 7 dias |

Não há transição para S3 Standard-IA: os arquivos têm poucos kB, abaixo do mínimo cobrado por objeto no IA (128 kB).

### Menor privilégio

Cada Lambda tem a sua própria role (módulo `lambda_function`), com escrita só no seu log group e apenas o acesso abaixo:

| Função | Fonte | Escreve em | Outros |
|---|---|---|---|
| `oltp-loader` | RDS como usuário mestre | — | `secretsmanager:GetSecretValue` só no segredo mestre do RDS |
| `extractor` | RDS como `etl_reader` (`rds-db:connect`) | Bronze (`rds_erp_ecommerce/` e `_control/`) | — |
| `silver` | Bronze (leitura) | Silver | — |
| `gold` | Silver (leitura) | Gold | — |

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

## CI/CD com OIDC

O `infra/bootstrap` também cria o provedor OIDC do GitHub e duas roles, sem nenhuma chave de acesso guardada no GitHub:

| Role | Quem assume | Permissões |
|---|---|---|
| `ecom-dp-github-plan` | Pull requests e a `main` deste repositório | `ReadOnlyAccess` + leitura e escrita do state (lockfile) |
| `ecom-dp-github-deploy` | Só jobs no environment `dev` do GitHub | `AdministratorAccess`, contido pela trust policy, pela aprovação manual do environment e pela sessão de 1 hora |

O workflow [`terraform.yml`](../.github/workflows/terraform.yml) roda `plan` em todo PR que toca `infra/`, `src/` ou `sql/` (resultado no resumo do job) e, sob demanda (*Run workflow*), `plan`, `apply` ou `destroy`. O `apply` também cria as views do Athena.

Configuração no GitHub, com os valores dos outputs do bootstrap:

```powershell
terraform -chdir=infra/bootstrap output
gh variable set AWS_PLAN_ROLE_ARN --body "<github_plan_role_arn>"
gh variable set TF_STATE_BUCKET --body "<state_bucket>"
# Environment "dev" (Settings > Environments), com "Required reviewers":
gh variable set AWS_DEPLOY_ROLE_ARN --env dev --body "<github_deploy_role_arn>"
gh secret set ALERT_EMAIL --env dev        # opcional: e-mail dos alarmes
```

Enquanto `AWS_PLAN_ROLE_ARN` não existir, o job de plan é pulado e o CI continua verde.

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
