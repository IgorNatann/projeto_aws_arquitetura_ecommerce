# Infraestrutura (Terraform)

Toda a infraestrutura da plataforma é código ([ADR 0001](../docs/adr/0001-terraform-como-iac.md)). O RDS e o bucket do data lake foram criados no console antes do Terraform e são **adotados por import**, sem recriação ([ADR 0007](../docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)).

```
infra/
├── bootstrap/     # bucket do state remoto e roles OIDC do GitHub (state local, aplicado uma única vez)
├── iam/           # guardrail do Free plan (policy aplicada pela CLI, ADR 0006)
├── modules/       # módulos reutilizáveis
└── envs/dev/      # ambiente dev: compõe os módulos (state remoto em S3)
```

> **Free plan:** a conta nunca pode ser convertida para o plano pago. Nada aqui usa AWS Organizations, IAM Identity Center, Control Tower ou serviços fora do Free plan ([ADR 0006](../docs/adr/0006-conta-free-plan-e-acesso-iam.md), [`CLAUDE.md`](../CLAUDE.md)).

## Pré-requisitos

- Terraform >= 1.10 (lockfile nativo do S3) e TFLint: `winget install Hashicorp.Terraform TerraformLinters.tflint`
- AWS CLI >= 2.32 (`winget install --id Amazon.AWSCLI -e`) e login com o usuário IAM da seção abaixo (`aws login`). Nunca versione chaves.

## Acesso à conta

O acesso é pelo usuário IAM `engenheiro-dados-igor`, no grupo `data_aws_retail_rds` (`AdministratorAccess` + guardrail `ecom-dp-free-plan-guardrail`). Ele não tem access key: CLI, Terraform e SDKs usam `aws login`, com credenciais temporárias de até 12 h. Foram criados uma vez pela CLI, com o root:

```powershell
aws accessanalyzer validate-policy --policy-type IDENTITY_POLICY --policy-document file://infra/iam/free-plan-guardrail.json
$conta = aws sts get-caller-identity --query Account --output text
aws iam create-policy --policy-name ecom-dp-free-plan-guardrail --policy-document file://infra/iam/free-plan-guardrail.json
aws iam create-group --group-name data_aws_retail_rds
aws iam attach-group-policy --group-name data_aws_retail_rds --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam attach-group-policy --group-name data_aws_retail_rds --policy-arn "arn:aws:iam::${conta}:policy/ecom-dp-free-plan-guardrail"
aws iam create-user --user-name engenheiro-dados-igor
aws iam add-user-to-group --group-name data_aws_retail_rds --user-name engenheiro-dados-igor
```

No console, uma vez (com o root): **IAM > Users > engenheiro-dados-igor > Security credentials**, *Enable console access* (senha) e *Assign MFA device*. Em cada máquina:

```powershell
aws logout                            # se houver sessão do root
aws login                             # abre o navegador: entre como engenheiro-dados-igor
aws sts get-caller-identity           # deve mostrar :user/engenheiro-dados-igor
```

Para conferir o guardrail:

```powershell
aws iam simulate-principal-policy --policy-source-arn "arn:aws:iam::${conta}:user/engenheiro-dados-igor" --action-names organizations:CreateOrganization freetier:UpgradeAccountPlan --query "EvaluationResults[].[EvalActionName,EvalDecision]" --output table
```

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

O primeiro `plan` importa o RDS, o security group dele e o bucket ([`imports.tf`](envs/dev/imports.tf)). Confira que ele mostra `3 to import` e **0 to destroy**, sem nenhum `must be replaced`. As mudanças esperadas nos recursos importados, todas em place e sem reboot, são:

| Recurso | Mudança | Por quê |
|---|---|---|
| RDS | `max_allocated_storage` 1000 → 0 | Autoescala de disco sairia do Free plan |
| RDS | `deletion_protection` e snapshot final | O banco guarda os dados do projeto |
| RDS | `iam_database_authentication_enabled` | Extractor entra sem senha |
| RDS | Sai do SG `default` da VPC | Menor privilégio: fica só o SG dedicado |
| RDS, SG e bucket | Tags `Project`, `Environment`, `ManagedBy` | `default_tags` do provider |

Depois do primeiro `apply`, os blocos de `imports.tf` viram no-op e podem ser removidos.

## Console ou Terraform: os dois caminhos

O RDS e o bucket foram criados **pelo console**, junto ao curso. Depois, o Terraform passou a **declarar exatamente os mesmos recursos** e a adotá-los por `import`. O projeto mostra os dois caminhos lado a lado: cada escolha feita no console tem um atributo correspondente no código.

| Escolha no console | Valor usado | No Terraform |
|---|---|---|
| **RDS** > Create database > Standard create > PostgreSQL | 18.3 | `aws_db_instance.engine`, `engine_version` ([`modules/rds`](modules/rds/main.tf)) |
| Template e classe | Free tier, `db.t4g.micro` | `instance_class` |
| Identificador e usuário mestre | `database-erp-postgres-rds-pipeline`, `root`, senha própria (sem Secrets Manager) | `identifier`, `username` (a senha não vai para o state) |
| Armazenamento | 20 GB gp2, criptografado | `allocated_storage`, `storage_type`, `storage_encrypted`. A autoescala até 1000 GB, padrão do console, é desligada (`max_allocated_storage = 0`). |
| Conectividade | VPC padrão, acesso público **sim**, SG novo | `db_subnet_group_name`, `publicly_accessible`, `aws_security_group.this` |
| Regra do SG | 5432 só para o IP de casa | Fora do Terraform: `scripts/rds_acesso_ip.py` (regras `admin:<nome>`) |
| Banco inicial | Nenhum (o schema fica no `postgres`) | `oltp_database_name = "postgres"` |
| **S3** > Create bucket (General purpose) | `amnz-s3-datalake-ecommerce` | `aws_s3_bucket.this` ([`modules/data_lake`](modules/data_lake/main.tf)) |
| Block all public access, SSE-S3 | Ligados | `aws_s3_bucket_public_access_block`, `aws_s3_bucket_server_side_encryption_configuration` |
| Pastas | `raw/`, `bronze/`, `silver/`, `gold/` | Prefixos usados pelas Lambdas e pela bucket policy (`layer_locations`) |

O que o console não faz e o Terraform acrescenta: política só HTTPS, isolamento do `raw/` ([ADR 0008](../docs/adr/0008-zona-de-pouso-raw.md)), lifecycle por prefixo, proteção contra exclusão e autenticação IAM no RDS.

Para criar a partir de outro ponto de partida:
- **Conta vazia, só Terraform:** remova [`envs/dev/imports.tf`](envs/dev/imports.tf). O `plan` passa a criar o bucket, o security group e o RDS. O `aws_db_instance` exige uma senha nessa criação: defina `manage_master_user_password = true` ou passe `password` por variável sensível.
- **Console primeiro (como no curso):** crie com as escolhas da tabela acima e rode o `plan`. Os blocos `import` adotam os recursos, e o `plan` mostra a diferença entre o que foi clicado e o que está no código, que deve ficar sem `destroy` nem `must be replaced`.

## Recursos do ambiente dev

| Arquivo | Recursos | Custo |
|---|---|---|
| `source.tf` | RDS PostgreSQL 18 `db.t4g.micro` existente (importado) e seu security group; na VPC padrão, S3 Gateway Endpoint e o SG das Lambdas (sem NAT, sem Interface Endpoint) | RDS e IPv4 público cobram por hora |
| `imports.tf` | Adoção do RDS, do SG e do bucket criados no console | — |
| `package.tf` | Zip único com `src/pipeline` e a CA do RDS (`.build/`, ignorado) | — |
| `data_lake.tf` | Bucket existente `amnz-s3-datalake-ecommerce` (privado, SSE-S3, só HTTPS, lifecycle por prefixo) e databases `silver`/`gold` no Glue | Por uso (centavos) |
| `extractor.tf`, `bronze.tf`, `silver.tf`, `gold.tf` | Lambdas do pipeline (arm64, layer AWS SDK for pandas), cada uma com a sua role | Por invocação (Free Tier) |
| `orchestration.tf` | Step Functions `ecom-dp-dev-pipeline`, EventBridge Scheduler (desligado por padrão) e tópico SNS de alertas | Por transição (Free Tier) |
| `observability.tf` | Alarmes (erros das Lambdas, falhas do Step Functions, Data Quality), assinatura de e-mail no SNS, dashboard e budget mensal ([detalhes](../docs/observabilidade.md)) | Alarmes e dashboard no Free Tier |
| `athena.tf` | Workgroup com limite de 100 MB por consulta, tabelas Silver e Gold no Glue (geradas dos contratos JSON) e consultas salvas de `docs/queries/` | Por TB lido (mínimo 10 MB/consulta) |

### Pipeline

```
Extrair ──► PromoverBronze ──► Silver ──► AvaliarDataQuality ──► Gold ──► Sucesso
   │              │              │              │ FAIL            │
   └──────────────┴──────────────┴──► NotificarFalha (SNS) ──► Falha
                              └──► NotificarFalhaDQ (SNS) ──► FalhaDataQuality
```

Cada tarefa tem retry para erros transitórios do Lambda (3 tentativas, backoff exponencial) e mais uma tentativa para qualquer erro. O `run_id` de todas as camadas é o nome da execução.

```powershell
$sm = terraform -chdir=infra/envs/dev output -raw state_machine_arn
aws stepfunctions start-execution --state-machine-arn $sm
```

O agendamento diário (`cron(0 6 * * ? *)`, horário de Brasília) começa desligado porque o RDS pode estar parado para poupar créditos. Para ligar: `-var pipeline_schedule_enabled=true`.

### Data lake

Bucket único `amnz-s3-datalake-ecommerce`, sem versionamento (as camadas são reconstruíveis a partir do RDS) e com `prevent_destroy`. As Lambdas recebem o local de cada camada como `bucket/prefixo`.

| Prefixo | Conteúdo | Lifecycle |
|---|---|---|
| `raw/` | Zona de pouso: `rds_erp_ecommerce/` (Parquet) e `_control/` (watermarks). Só Extractor e Bronze leem ou escrevem; ninguém apaga ([ADR 0008](../docs/adr/0008-zona-de-pouso-raw.md)) | `rds_erp_ecommerce/` expira em 90 dias |
| `bronze/` | Cópia validada do `raw/` (`rds_erp_ecommerce/`) | — |
| `silver/` | Tabelas limpas, `_quarantine/` e relatórios de DQ | `_quarantine/` expira em 90 dias |
| `gold/` | Fatos e dimensões | — |
| `athena-results/` | Resultados do Athena | Expira em 7 dias |

Multipart incompleto é abortado em 7 dias no bucket todo.

Não há transição para S3 Standard-IA: os arquivos têm poucos kB, abaixo do mínimo cobrado por objeto no IA (128 kB).

### Menor privilégio

Cada Lambda tem a sua própria role (módulo `lambda_function`), com escrita só no seu log group e apenas o acesso abaixo. As camadas dividem o bucket, então o isolamento é por prefixo:

| Função | Fonte | Escreve em | Outros |
|---|---|---|---|
| `extractor` (na VPC) | RDS como `etl_reader` (`rds-db:connect`) | `raw/rds_erp_ecommerce/` e `raw/_control/` | `ListBucket` sem condição (404 do watermark) |
| `bronze` | `raw/rds_erp_ecommerce/` (leitura por chave) | `bronze/rds_erp_ecommerce/` | — |
| `silver` | `bronze/rds_erp_ecommerce/` (leitura) | `silver/` | `ListBucket` só em `bronze/rds_erp_ecommerce/*` e `silver/*` |
| `gold` | Tabelas de `silver/` (leitura) | `gold/` | `ListBucket` só em `silver/*` |

Além das roles, a bucket policy nega `raw/*` a qualquer principal que não seja o Extractor, a Bronze ou o root, e nega apagar os arquivos de pouso ([ADR 0008](../docs/adr/0008-zona-de-pouso-raw.md)). Rede e credenciais: [ADR 0007](../docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md).

### Acesso ao RDS da máquina de desenvolvimento

O RDS é público, mas o security group só libera a 5432 para o SG das Lambdas e para IPs `/32` com a descrição `admin:<nome>`. Essas regras ficam fora do Terraform (o IP muda e o CI não pode apagá-las) e são geridas pelo script:

```powershell
uv run python scripts/rds_acesso_ip.py --listar
uv run python scripts/rds_acesso_ip.py --nome trabalho            # libera o IP público atual
uv run python scripts/rds_acesso_ip.py --nome casa --ip <ip>      # IP de outra máquina
uv run python scripts/rds_acesso_ip.py --nome trabalho --revogar  # remove
```

Rodar de novo com o mesmo `--nome` troca o IP antigo pelo novo.

### Carga do OLTP no RDS

O RDS da conta **já está carregado**. Os comandos abaixo valem para um banco novo ou recriado. Com o IP liberado e o `.env` apontando para o RDS (`PGHOST` = output `rds_address`, `PGUSER=root`):

```powershell
uv run python scripts/apply_oltp.py          # sql/oltp/: schema e carga (aborta se já houver dados)
uv run python scripts/apply_oltp.py --aws    # sql/aws/: usuários etl_reader e engenheiro-dados-igor (idempotente)
```

O `--aws` não depende da carga e pode rodar num banco já carregado. Ele é necessário antes do primeiro `apply`, porque o Extractor entra como `etl_reader`.

No RDS da conta, o schema está no banco **`postgres`**: o console não criou banco inicial. O `PGDATABASE` do `.env` e a variável `oltp_database_name` (padrão `postgres`) precisam apontar para ele. Em outra instância, `uv run python scripts/rds_admin.py bancos` mostra em qual banco o schema está.

O `--aws` aplica todo o `sql/aws/`: o `etl_reader` do Extractor e o usuário `engenheiro-dados-igor` (mesmo nome do usuário IAM), com acesso total ao schema do projeto. O dia a dia no banco (DBeaver) é com ele, não com o `root` ([`sql/aws/README.md`](../sql/aws/README.md)). A senha dele é gerada à parte e mostrada uma única vez:

```powershell
uv run python scripts/rds_admin.py senha --usuario engenheiro-dados-igor
```

### Fim da sessão

O RDS guarda os dados do projeto e tem proteção contra exclusão, então não é destruído entre as sessões. Para poupar créditos, pare a instância (a AWS religa sozinha depois de 7 dias):

```powershell
aws rds stop-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline
aws rds start-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline
```

O resto do ambiente cobra por uso. Um `terraform destroy` remove Lambdas, Step Functions, alarmes e endpoint, mas falha no RDS (proteção) e no bucket (`prevent_destroy`), de propósito.

## CI/CD com OIDC

O `infra/bootstrap` também cria o provedor OIDC do GitHub e duas roles, sem nenhuma chave de acesso guardada no GitHub:

| Role | Quem assume | Permissões |
|---|---|---|
| `ecom-dp-github-plan` | Pull requests e a `main` deste repositório | `ReadOnlyAccess` + leitura e escrita do state (lockfile) |
| `ecom-dp-github-deploy` | Só jobs no environment `dev` do GitHub | `AdministratorAccess` + guardrail do Free plan, contido pela trust policy, pela aprovação manual do environment e pela sessão de 1 hora |

O workflow [`terraform.yml`](../.github/workflows/terraform.yml) roda `plan` em todo PR que toca `infra/`, `src/` ou `sql/` (resultado no resumo do job) e, sob demanda (*Run workflow*), `plan`, `apply` ou `destroy`. O `apply` também cria as views do Athena.

O bootstrap anexa a policy `ecom-dp-free-plan-guardrail` à role de deploy, então ela precisa existir antes (seção [Acesso à conta](#acesso-à-conta)).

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
