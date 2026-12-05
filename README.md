# Plataforma de Dados E-commerce na AWS

Projeto de portfólio de engenharia de dados: uma plataforma de dados serverless na AWS que extrai dados transacionais de um e-commerce (RDS PostgreSQL), processa em camadas (Bronze, Silver e Gold) e disponibiliza um modelo analítico consultável via Athena.

> **Status:** em desenvolvimento iterativo. Os itens marcados com 🚧 estão planejados e ainda não foram implementados. Veja o [roadmap](#roadmap).

## Arquitetura

![Arquitetura da plataforma de dados](img/data_plataform_architecture.png)

**Região:** US East (Ohio), `us-east-2`.

```
RDS PostgreSQL ──► Lambda Extractor ──► S3 Bronze ──► Lambda Silver ──► S3 Silver ──► Lambda Gold ──► S3 Gold ──► Athena ──► Usuário/Relatório
 (E-Commerce DB)                        (dados raw)   (Data Quality)    (limpo)       (modelo OLAP)   (analítico)  (consumo)
                      └──────────────── orquestrado por AWS Step Functions ────────────────┘
```

### Camadas

| Camada | Serviço | Responsabilidade |
|---|---|---|
| Fonte | RDS PostgreSQL | Banco transacional do e-commerce |
| Extração | Lambda Extractor | Lê o RDS e grava os dados brutos (RAW) no Bronze |
| Bronze | S3 | Dados brutos, sem transformação |
| Silver | Lambda Silver + S3 | Limpeza, tipagem, deduplicação e validações de Data Quality |
| Gold | Lambda Gold + S3 | Modelo OLAP (fatos e dimensões) pronto para análise |
| Consumo | Athena | Consultas SQL sobre a camada Gold |
| Orquestração | Step Functions | Encadeia as etapas do pipeline, com retries e tratamento de falhas |
| Governança | IAM, Glue Data Catalog | Controle de acesso e catálogo de metadados |
| Observabilidade | CloudWatch, SNS | Logs, métricas, alarmes e notificações |

## Stack

- **Cloud:** AWS (Lambda, S3, RDS, Step Functions, Athena, Glue Data Catalog, IAM, CloudWatch, SNS)
- **Infraestrutura como código:** Terraform (state remoto em S3 com lockfile nativo; validate e tflint no pre-commit)
- **Linguagem e ambiente:** Python 3.12, gerenciado com [uv](https://docs.astral.sh/uv/)
- **Ambiente local:** Docker e Docker Compose (OLTP simulado)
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
├── docs/           # volumetria do OLTP e ADRs (decisões de arquitetura)
├── infra/          # Terraform: bootstrap do state, módulos e ambientes (ver infra/README.md)
├── sql/aws/        # SQL só do RDS (usuário do Extractor com autenticação IAM)
├── src/pipeline/   # código das Lambdas (um pacote, um handler por função)
├── tests/          # testes automatizados (pytest)
└── scripts/        # utilitários: apply_oltp.py (carga do OLTP); deploy/destroy 🚧
```

## Roadmap

**Andamento atual:** Fases 0 a 8 com código pronto e validado localmente: bootstrap do state, VPC privada, RDS, Lambda de carga do OLTP ([ADR 0004](docs/adr/0004-rede-e-credenciais-do-rds.md)), data lake, Extractor incremental, Silver com Data Quality, Gold em star schema (pipeline testado de ponta a ponta com moto e o OLTP do Docker), orquestração com Step Functions, consumo no Athena (views e consultas validadas no DuckDB) e observabilidade (alarmes, SNS, dashboard e budget). Fase 9 com o CI de Terraform por OIDC pronto. Falta o primeiro `apply` na conta AWS, que destrava a medição de custos e o fechamento da documentação.

Legenda: ✅ concluído · ☁️ código pronto e validado localmente, falta aplicar na AWS · 🔄 em andamento · ⬜ pendente. O detalhe de cada item está nas [issues](../../issues).

| Fase | Item | Status | Issue |
|---|---|---|---|
| 0 – Fundação | Tooling: uv, pre-commit, CI, convenções | ✅ | [#1](../../issues/1) |
| 0 – Fundação | ADRs: Terraform, arquitetura medalhão, ambientes ([`docs/adr/`](docs/adr/README.md)) | ✅ | [#20](../../issues/20) |
| 0 – Fundação | Bootstrap do Terraform (state remoto em S3, [`infra/`](infra/README.md)) | ☁️ | [#5](../../issues/5) |
| 1 – Fonte | Scripts SQL do OLTP (`sql/oltp/`) | ✅ | [#2](../../issues/2) |
| 1 – Fonte | Runner de carga com conexão via `.env` | ✅ | [#3](../../issues/3) |
| 1 – Fonte | Ambiente local do OLTP com Docker | ✅ | [#4](../../issues/4) |
| 1 – Fonte | VPC e RDS PostgreSQL via Terraform, carga pela Lambda `oltp-loader` | ☁️ | [#6](../../issues/6) |
| 2 – Data lake | Buckets S3, IAM de menor privilégio, Glue Data Catalog | ☁️ | [#7](../../issues/7) |
| 3 – Extractor | Lambda RDS → Bronze (extração incremental, [ADR 0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md)) | ☁️ | [#8](../../issues/8) |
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

O projeto roda em conta AWS com Free Tier e créditos. A meta é manter o custo baixo, usando serviços que escalam a zero e destruindo os recursos que cobram por hora (como o RDS) fora das sessões de desenvolvimento.

| Recurso | Como cobra | Controle |
|---|---|---|
| RDS `db.t4g.micro` | Por hora ligada | `terraform destroy` ao fim da sessão |
| Interface Endpoint do Secrets Manager | Por hora (~USD 0,01) | Só necessário para a carga do OLTP; `enable_secretsmanager_endpoint=false` |
| Segredo do RDS | ~USD 0,40/mês | Some com o RDS |
| Lambda, Step Functions, S3, Glue, Athena, CloudWatch | Por uso | Volume de kB; workgroup corta consultas acima de 100 MB |
| NAT Gateway | Não existe | Evitado por desenho ([ADR 0004](docs/adr/0004-rede-e-credenciais-do-rds.md)) |

O budget mensal (`monthly_budget_usd`) avisa em 80% do gasto real e 100% do previsto. 🚧 Os custos medidos após o primeiro deploy serão documentados aqui.

## Como executar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Docker (para o ambiente local).

### Ambientes

O projeto separa explicitamente o ambiente **local** (Docker) do ambiente **AWS** (RDS). Cada um tem seu arquivo de configuração, e o runner só fala com o banco do arquivo que você escolher.

| | Local (Docker) | AWS (RDS) |
|---|---|---|
| Para que serve | Desenvolver e testar sem custo | Pipeline real da plataforma |
| Banco | PostgreSQL 16 em container, `localhost:5433` | RDS PostgreSQL em `us-east-2` |
| Carga | Automática na 1ª subida (`docker-entrypoint-initdb.d`) | Lambda `oltp-loader` na VPC, pois o RDS é privado ([`infra/README.md`](infra/README.md)) |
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

O runner executa tudo numa única transação e aborta se o banco já tiver sido carregado. Ele também serve para qualquer Postgres alcançável pelo `.env`; o RDS da plataforma é privado e recebe a carga pela Lambda `oltp-loader`. Os testes marcados `integration` rodam o pipeline contra o OLTP do Docker e são pulados se ele não estiver no ar. Detalhes do modelo e das inconsistências propositais em [`sql/oltp/README.md`](sql/oltp/README.md). Bootstrap do state e deploy da infraestrutura: [`infra/README.md`](infra/README.md).

## Licença

🚧 A definir.
