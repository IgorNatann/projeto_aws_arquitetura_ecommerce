# Plataforma de Dados E-commerce na AWS

Projeto de portfólio de engenharia de dados: uma plataforma de dados serverless na AWS que extrai dados transacionais de um e-commerce (RDS PostgreSQL), processa em camadas (Bronze, Silver e Gold) e disponibiliza um modelo analítico consultável via Athena.

> **Status:** em desenvolvimento iterativo. Os itens marcados com 🚧 estão planejados e ainda não foram implementados. Veja o [roadmap](#roadmap).

## Arquitetura

![Arquitetura da plataforma de dados](img/data_plataform_architecture.png)

**Região:** US East (Ohio), `us-east-2`. **Conta:** Free plan, que nunca é convertido para o plano pago ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).

```
RDS PostgreSQL ──► Lambda Extractor ──► S3 raw ──► Lambda Bronze ──► S3 Bronze ──► Lambda Silver ──► S3 Silver ──► Lambda Gold ──► S3 Gold ──► Athena
 (E-Commerce DB)                     (pouso isolado) (contrato)       (validado)    (Data Quality)    (limpo)       (modelo OLAP)  (analítico)  (consumo)
                      └──────────────── orquestrado por AWS Step Functions ────────────────┘
```

O RDS e o bucket do data lake foram criados pelo console, junto ao curso, e depois declarados no Terraform e adotados por import, sem recriação ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)). O projeto mostra os dois caminhos: a [comparação console × Terraform](infra/README.md#console-ou-terraform-os-dois-caminhos) liga cada escolha do console ao atributo correspondente no código. O data lake é um bucket único, com uma pasta por camada.

### Camadas

| Camada | Serviço | Responsabilidade |
|---|---|---|
| Fonte | RDS PostgreSQL 18 (`database-erp-postgres-rds-pipeline`) | Banco transacional do e-commerce; endpoint público restrito por allowlist de IP |
| Extração | Lambda Extractor (na VPC padrão) | Lê o RDS com autenticação IAM e grava os dados brutos na zona de pouso |
| Pouso (raw) | S3 `amnz-s3-datalake-ecommerce/raw/` | Primeiro ponto de repouso: isolado na bucket policy (só Extractor e Bronze), imutável, fora do Athena ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)) |
| Bronze | Lambda Bronze + S3 `…/bronze/` | Promove do pouso só o que passa no contrato (schema, linhas, chave); dados brutos, sem transformação |
| Silver | Lambda Silver + S3 `…/silver/` | Limpeza, tipagem, deduplicação e validações de Data Quality |
| Gold | Lambda Gold + S3 `…/gold/` | Modelo OLAP (fatos e dimensões) pronto para análise |
| Consumo | Athena | Consultas SQL sobre a camada Gold |
| Orquestração | Step Functions | Encadeia as etapas do pipeline, com retries e tratamento de falhas |
| Governança | IAM, Glue Data Catalog | Controle de acesso (inclui o guardrail do Free plan) e catálogo de metadados |
| Observabilidade | CloudWatch, SNS | Logs, métricas, alarmes e notificações |

## Stack

- **Cloud:** AWS (Lambda, S3, RDS, Step Functions, Athena, Glue Data Catalog, IAM, CloudWatch, SNS)
- **Infraestrutura como código:** Terraform (state remoto em S3 com lockfile nativo; validate e tflint no pre-commit; recursos pré-existentes adotados com `import`)
- **Linguagem e ambiente:** Python 3.12, gerenciado com [uv](https://docs.astral.sh/uv/)
- **Ambiente local:** Docker e Docker Compose (OLTP simulado em PostgreSQL 18, a mesma versão do RDS)
- **Formato de dados:** Parquet (pyarrow; pandas, pyarrow e pg8000 vêm da layer gerenciada AWS SDK for pandas)
- **Qualidade e CI:** pre-commit (ruff, sqlfluff, gitleaks, Conventional Commits) e GitHub Actions; pytest

## Estrutura do repositório

```
.
├── README.md
├── CONTRIBUTING.md # setup (uv, pre-commit), fluxo git e convenções
├── img/            # diagramas de arquitetura
├── sql/oltp/       # scripts de criação e carga do banco de origem (RDS PostgreSQL)
├── docker/oltp/    # imagem do OLTP local (Postgres + schema e carga embutidos)
├── compose.yaml    # sobe o OLTP local com um comando
├── CLAUDE.md       # regras para agentes de código (Free plan, recursos adotados)
├── docs/           # volumetria do OLTP e ADRs (decisões de arquitetura)
├── infra/          # Terraform: bootstrap do state, módulos, ambientes e iam/ (guardrail)
├── sql/aws/        # SQL só do RDS (usuário do Extractor com autenticação IAM)
├── src/pipeline/   # código das Lambdas (um pacote, um handler por função)
├── tests/          # testes automatizados (pytest)
└── scripts/        # apply_oltp.py (carga do OLTP), rds_acesso_ip.py (libera o IP no RDS), rds_admin.py (bancos e senhas), athena_views.py
```

## Roadmap

**Andamento atual:** Fases 0 a 8 com código pronto e validado localmente: bootstrap do state, data lake, Extractor incremental, Silver com Data Quality, Gold em star schema (pipeline testado de ponta a ponta com moto e o OLTP do Docker em PostgreSQL 18), orquestração com Step Functions, consumo no Athena (views e consultas validadas no DuckDB) e observabilidade (alarmes, SNS, dashboard e budget). O Terraform foi adaptado à conta real: adota o RDS e o bucket criados no console ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)), e o `plan` contra a conta não recria nada (3 imports, 0 destruições). O acesso é por usuário IAM com guardrail do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)). Fase 9 com o CI de Terraform por OIDC pronto. Falta o primeiro `apply` na conta AWS, que destrava a medição de custos e o fechamento da documentação.

Legenda: ✅ concluído · ☁️ código pronto e validado localmente, falta aplicar na AWS · 🔄 em andamento · ⬜ pendente. O detalhe de cada item está nas [issues](../../issues).

| Fase | Item | Status | Issue |
|---|---|---|---|
| 0 – Fundação | Tooling: uv, pre-commit, CI, convenções | ✅ | [#1](../../issues/1) |
| 0 – Fundação | ADRs: Terraform, arquitetura medalhão, ambientes ([`docs/adr/`](docs/adr/README.md)) | ✅ | [#20](../../issues/20) |
| 0 – Fundação | Bootstrap do Terraform (state remoto em S3, [`infra/`](infra/README.md)) | ☁️ | [#5](../../issues/5) |
| 0 – Fundação | Acesso por usuário IAM e guardrail do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)) | ✅ | — |
| 1 – Fonte | Scripts SQL do OLTP (`sql/oltp/`) | ✅ | [#2](../../issues/2) |
| 1 – Fonte | Runner de carga com conexão via `.env` | ✅ | [#3](../../issues/3) |
| 1 – Fonte | Ambiente local do OLTP com Docker | ✅ | [#4](../../issues/4) |
| 1 – Fonte | RDS PostgreSQL existente adotado pelo Terraform, allowlist de IP e carga por `apply_oltp.py` ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)) | ☁️ | [#6](../../issues/6) |
| 2 – Data lake | Bucket existente (uma pasta por camada), IAM de menor privilégio por prefixo, Glue Data Catalog | ☁️ | [#7](../../issues/7) |
| 3 – Extractor | Lambda RDS → `raw/` (extração incremental, [ADR 0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md)) e promoção validada para o Bronze ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)) | ☁️ | [#8](../../issues/8) |
| 4 – Silver | Limpeza e Data Quality ([regras](docs/data-quality.md)) | ☁️ | [#9](../../issues/9) |
| 5 – Gold | Modelo dimensional (OLAP, [star schema](docs/modelo-dimensional.md)) | ☁️ | [#10](../../issues/10) |
| 6 – Orquestração | Step Functions e agendamento | ☁️ | [#11](../../issues/11) |
| 7 – Consumo | Workgroup Athena, tabelas, views e [consultas de exemplo](docs/queries/README.md) | ☁️ | [#12](../../issues/12) |
| 8 – Observabilidade | Alarmes, SNS, dashboard e AWS Budget ([detalhes](docs/observabilidade.md)) | ☁️ | [#13](../../issues/13) |
| 9 – CI/CD | Deploy com OIDC e `terraform plan` em PR ([workflow](.github/workflows/terraform.yml)); faltam custos medidos e documentação final | 🔄 | [#14](../../issues/14) |

> Regra do projeto: todo PR atualiza esta tabela e a seção "Andamento atual".

## Princípios de desenvolvimento

- Infraestrutura 100% como código e reproduzível.
- Menor privilégio no IAM e sem credenciais no repositório.
- Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/) e entregas em incrementos pequenos.
- Decisões arquiteturais registradas em ADRs.
- Foco em baixo custo: serviços serverless e guardrails de orçamento.

## Custos

O projeto roda numa conta no **Free plan**: os créditos pagam o uso, a conta expira em 03/06/2027 (ou quando os créditos acabarem) e **nunca** é convertida para o plano pago ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)). A meta é gastar o mínimo de créditos, com serviços que escalam a zero e sem nada que cobre por hora além do RDS.

| Recurso | Como cobra | Controle |
|---|---|---|
| RDS `db.t4g.micro` (20 GB gp2) | Por hora ligada | Parar fora de uso (`aws rds stop-db-instance`; religa sozinho após 7 dias). Disco fixo em 20 GB, sem autoescala. |
| IPv4 público do RDS | Por hora (~USD 0,005) | Consequência do endpoint público ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)) |
| Lambda, Step Functions, S3, Glue, Athena, CloudWatch | Por uso | Volume de kB; workgroup corta consultas acima de 100 MB |
| S3 Gateway Endpoint | Gratuito | — |
| NAT Gateway, Interface Endpoints, Secrets Manager | Não existem | Evitados por desenho ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)) |

O budget mensal (`monthly_budget_usd`) avisa em 80% do gasto real e 100% do previsto. 🚧 Os custos medidos após o primeiro deploy serão documentados aqui.

## Como executar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Docker (para o ambiente local).

### Ambientes

O projeto separa explicitamente o ambiente **local** (Docker) do ambiente **AWS** (RDS). Cada um tem seu arquivo de configuração, e o runner só fala com o banco do arquivo que você escolher.

| | Local (Docker) | AWS (RDS) |
|---|---|---|
| Para que serve | Desenvolver e testar sem custo | Pipeline real da plataforma |
| Banco | PostgreSQL 18 em container, `127.0.0.1:5433` (banco `ecommerce`, usuário e senha `postgres`) | RDS PostgreSQL 18 em `us-east-2` (`database-erp-postgres-rds-pipeline`, banco `postgres`, usuário `root`) |
| Acesso | Só `localhost` | IP da máquina liberado no security group: `uv run python scripts/rds_acesso_ip.py --nome <maquina>` |
| Carga | Automática na 1ª subida (`docker-entrypoint-initdb.d`) | `scripts/apply_oltp.py` com o `.env` e depois `--aws` (usuário `etl_reader`) |
| Configuração | `.env.local` (de `.env.local.example`) | `.env` (de `.env.example`) |
| Credenciais | Descartáveis, só do container | Reais, nunca versionadas |

### OLTP local com Docker

```powershell
docker compose up -d --build --wait    # sobe o Postgres já com schema e carga (49 clientes, 30 produtos, 500 pedidos)
docker compose exec oltp psql -U postgres -d ecommerce
docker compose down -v                 # destrói o container e zera os dados
```

O container só fica `healthy` depois que a carga termina. Para mudar usuário, senha ou porta: `Copy-Item .env.local.example .env.local` e `docker compose --env-file .env.local up -d --build --wait`. O `compose.yaml` usa apenas variáveis `OLTP_*` para nunca absorver as credenciais do `.env` da AWS.

### Runner e testes

```powershell
uv sync                                                     # ambiente e dependências
uv run python scripts/apply_oltp.py --dry-run               # lista os scripts, sem conectar
uv run python scripts/apply_oltp.py --env-file .env.local   # aplica sql/oltp/ num Postgres alcançável (Docker)
uv run pytest                                               # testes unitários (moto) e de integração
uv run pytest -m "not integration"                          # só os que não precisam do Docker
```

O runner executa tudo numa única transação e aborta se o banco já tiver sido carregado. Ele serve para qualquer Postgres alcançável pelo arquivo de ambiente, inclusive o RDS, desde que o IP da máquina esteja liberado (`scripts/rds_acesso_ip.py`). No RDS, rode também `uv run python scripts/apply_oltp.py --aws`, que cria o usuário `etl_reader` do Extractor e é idempotente. Os testes marcados `integration` rodam o pipeline contra o OLTP do Docker e são pulados se ele não estiver no ar. Detalhes do modelo e das inconsistências propositais em [`sql/oltp/README.md`](sql/oltp/README.md). Bootstrap do state e deploy da infraestrutura: [`infra/README.md`](infra/README.md).

## Licença

🚧 A definir.
