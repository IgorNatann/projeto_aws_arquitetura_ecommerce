# Plataforma de Dados E-commerce na AWS

[![CI](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![AWS SAM](https://img.shields.io/badge/AWS-SAM-FF9900?logo=amazonwebservices&logoColor=white)
![AWS Free plan](https://img.shields.io/badge/AWS-Free%20plan-FF9900?logo=amazonwebservices&logoColor=white)

Plataforma de dados **serverless** na AWS, construída como projeto de portfólio de engenharia de dados. Ela extrai os dados transacionais de um e-commerce (RDS PostgreSQL), passa por uma zona de pouso isolada e pelas camadas Bronze, Silver e Gold, e entrega um modelo dimensional consultável no Athena. Tudo é orquestrado pelo Step Functions, declarado em AWS SAM e testado no CI.

> *English summary:* serverless data platform on AWS (Lambda, S3, Step Functions, Athena, Glue) that extracts an e-commerce OLTP database (RDS PostgreSQL) incrementally into an isolated raw landing zone, promotes it through contract-validated Bronze, data-quality-checked Silver and a star-schema Gold layer. Infrastructure as code with AWS SAM (the console-created RDS and bucket stay outside the stack), least-privilege IAM, GitHub Actions with OIDC, 110 automated tests and 8 architecture decision records.

**Status:** código completo e testado localmente (fases 0 a 8). O primeiro deploy na AWS está em andamento ([#38](../../issues/38)). Veja o [roadmap](#roadmap).

## Destaques técnicos

- **Arquitetura medalhão com zona de pouso isolada.** Só o Extractor, que é a única peça com acesso ao banco, escreve em `raw/`. Uma Lambda separada promove para o Bronze só o que passa no **contrato de dados** (schema, linhas e chave), no esquema tudo ou nada ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)).
- **Extração incremental** por watermark, com entrega *at-least-once* e deduplicação na Silver ([ADR 0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md)).
- **Data Quality com quarentena.** As linhas inválidas vão para `_quarantine/` com o motivo, e acima do limite o pipeline para e notifica ([regras](docs/data-quality.md)).
- **Modelo dimensional** (star schema) com fatos de pedidos, itens e pagamentos, tipado por contratos JSON que também geram as tabelas do Glue ([modelo](docs/modelo-dimensional.md)).
- **AWS SAM** (`infra/sam/template.yaml`) como infraestrutura das Lambdas. O RDS e o bucket, que guardam dados reais, ficam fora da stack, então apagá-la nunca apaga dados ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)).
- **Segurança e custo:**
  - IAM de menor privilégio por prefixo do S3;
  - RDS com allowlist de IP e autenticação IAM para o Extractor, sem senha;
  - sem NAT nem Interface Endpoints;
  - um **guardrail IAM** que impede a conta de sair do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
- **Engenharia de software:**
  - 110 testes com pytest, incluindo integração ponta a ponta contra o PostgreSQL 18 em Docker;
  - pre-commit com ruff, sqlfluff e gitleaks;
  - Conventional Commits e versões SemVer;
  - CI no GitHub Actions e deploy por OIDC, sem chaves guardadas;
  - [8 ADRs](docs/adr/README.md) com alternativas e consequências.

## Arquitetura

**Região:** US East (Ohio), `us-east-2`. **Conta:** Free plan, que nunca é convertido para o plano pago.

```mermaid
flowchart LR
    rds[("RDS PostgreSQL 18<br/>OLTP do e-commerce")]
    subgraph sfn["AWS Step Functions"]
        direction LR
        ext["λ Extractor<br/>incremental, IAM auth"]
        raw[("S3 raw/<br/>pouso isolado")]
        brz["λ Bronze<br/>contrato de dados"]
        bronze[("S3 bronze/")]
        slv["λ Silver<br/>Data Quality"]
        silver[("S3 silver/<br/>+ quarentena")]
        gld["λ Gold<br/>star schema"]
        gold[("S3 gold/")]
        ext --> raw --> brz --> bronze --> slv --> silver --> gld --> gold
    end
    rds --> ext
    gold --> athena["Athena<br/>views e consultas"] --> user(["Analista / BI"])
    glue["Glue Data Catalog"] -.-> athena
    sfn -. falhas e DQ .-> sns["SNS + CloudWatch<br/>alarmes, dashboard, budget"]
```

Nota: a Lambda de extração atual grava direto em `bronze/`, e a zona `raw/` do diagrama está suspensa ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). O RDS e o bucket foram criados pelo console, junto ao curso, e continuam fora da stack SAM ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). O data lake é um bucket único, com uma pasta por camada.

<details>
<summary>Diagrama original do curso (antes da zona de pouso e da Lambda Bronze)</summary>

![Arquitetura original da plataforma de dados](img/data_plataform_architecture.png)

</details>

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

- **Cloud:** AWS (Lambda, S3, RDS PostgreSQL, Secrets Manager, CloudFormation, IAM, CloudWatch Logs). Step Functions, Athena, Glue e SNS têm código em `src/pipeline/`, mas ainda não estão na stack
- **Infraestrutura como código:** AWS SAM / CloudFormation (`infra/sam/template.yaml`; `sam validate --lint`, `sam build`, `sam deploy`)
- **Linguagem e ambiente:** Python 3.12, gerenciado com [uv](https://docs.astral.sh/uv/)
- **Ambiente local:** Docker e Docker Compose (OLTP simulado em PostgreSQL 18, a mesma versão do RDS)
- **Lambda de extração (`infra/sam/lambda_extract/`):** `psycopg2-binary` 2.9.10 (driver PostgreSQL, empacotado pelo `sam build` via `requirements.txt`), `boto3` (já vem no runtime Python 3.12 da Lambda: S3 e Secrets Manager) e as bibliotecas padrão `csv`, `io`, `json` e `logging`. Lê as credenciais do banco no Secrets Manager e grava CSV no S3.
- **Formato de dados (pipeline em `src/pipeline/`):** Parquet (pyarrow; pandas, pyarrow e pg8000 vêm da layer gerenciada AWS SDK for pandas)
- **Qualidade e CI:** pre-commit (ruff, sqlfluff, gitleaks, Conventional Commits) e GitHub Actions; pytest

## Decisões de arquitetura

| ADR | Decisão |
|---|---|
| [0001](docs/adr/0001-terraform-como-iac.md) | Terraform como infraestrutura como código (substituída pela 0009) |
| [0002](docs/adr/0002-arquitetura-medalhao-serverless.md) | Arquitetura medalhão serverless |
| [0003](docs/adr/0003-ambientes-local-docker-e-aws.md) | Ambientes separados: local (Docker) e AWS |
| [0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md) | Extração incremental por chave e layout dos arquivos |
| [0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md) | Conta sempre no Free plan e acesso por usuário IAM |
| [0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md) | Adoção do RDS e do bucket criados no console |
| [0008](docs/adr/0008-zona-de-pouso-raw.md) | Zona de pouso `raw/` isolada e promoção por contrato |
| [0009](docs/adr/0009-sam-no-lugar-do-terraform.md) | AWS SAM no lugar do Terraform |

Índice completo, com as decisões substituídas: [`docs/adr/`](docs/adr/README.md).

## Como executar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Docker (para o ambiente local).

### Ambientes

O projeto separa explicitamente o ambiente **local** (Docker) do ambiente **AWS** (RDS). Cada um tem seu arquivo de configuração, e o runner só fala com o banco do arquivo que você escolher.

| | Local (Docker) | AWS (RDS) |
|---|---|---|
| Para que serve | Desenvolver e testar sem custo | Pipeline real da plataforma |
| Banco | PostgreSQL 18 em container, `127.0.0.1:5433` (banco `ecommerce`, usuário e senha `postgres`) | RDS PostgreSQL 18 em `us-east-2` (`database-erp-postgres-rds-pipeline`, banco `postgres`) |
| Acesso | Só `localhost` | IP da máquina liberado no security group: `uv run python scripts/rds_acesso_ip.py --nome <maquina>` |
| Usuário | `postgres` | `engenheiro-dados-igor` no dia a dia; `root` só para administração ([#37](../../issues/37)) |
| Carga | Automática na 1ª subida (`docker-entrypoint-initdb.d`) | `scripts/apply_oltp.py` com o `.env` e depois `--aws` (usuários do banco) |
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

O runner executa tudo numa única transação e aborta se o banco já tiver sido carregado. Ele serve para qualquer Postgres alcançável pelo arquivo de ambiente, inclusive o RDS, desde que o IP da máquina esteja liberado (`scripts/rds_acesso_ip.py`). No RDS, o `uv run python scripts/apply_oltp.py --aws` cria os usuários do banco e é idempotente. Os testes marcados `integration` rodam o pipeline contra o OLTP do Docker e são pulados se ele não estiver no ar. Detalhes do modelo e das inconsistências propositais em [`sql/oltp/README.md`](sql/oltp/README.md). Acesso à conta: [`docs/acesso-a-conta.md`](docs/acesso-a-conta.md).

## Roadmap

**Andamento atual:**
- **Fases 0 a 8: código pronto e validado localmente.** Inclui bootstrap do state, data lake, Extractor incremental com zona de pouso, promoção por contrato, Silver com Data Quality, Gold em star schema, orquestração, Athena e observabilidade.
- **Validação local:** o pipeline foi testado de ponta a ponta com moto e o OLTP do Docker, e as views e consultas foram executadas no DuckDB.
- **Troca para SAM:** o Terraform foi removido (a tag `pre-sam` guarda o estado anterior). A infraestrutura passa a ser um `template.yaml`, começando pela Lambda que lê o RDS e grava no S3 ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). Bronze, Silver, Gold, Step Functions, Athena e observabilidade têm código em `src/pipeline/`, mas ainda não têm infraestrutura no template.
- **Fase 9:** o workflow de deploy foi removido junto com o Terraform; o CI de testes e pre-commit continua.
- **Falta:** o `template.yaml` e o primeiro `sam deploy` ([#38](../../issues/38)), a decisão sobre as credenciais do banco (Secrets Manager ou IAM) e o acesso sem o `root` ([#37](../../issues/37)).

Legenda: ✅ concluído · ☁️ código pronto e validado localmente, falta aplicar na AWS · 🔄 em andamento · ⬜ pendente. O detalhe de cada item está nas [issues](../../issues).

| Fase | Item | Status | Issue |
|---|---|---|---|
| 0 – Fundação | Tooling: uv, pre-commit, CI, convenções | ✅ | [#1](../../issues/1) |
| 0 – Fundação | ADRs: arquitetura medalhão, ambientes, SAM ([`docs/adr/`](docs/adr/README.md)) | ✅ | [#20](../../issues/20) |
| 0 – Fundação | Bootstrap do Terraform removido: o SAM não precisa de state remoto ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)) | ✅ | [#5](../../issues/5) |
| 0 – Fundação | Usuário IAM e guardrail do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)) prontos; falta deixar o `root` no dia a dia e criar o usuário do banco | 🔄 | [#37](../../issues/37) |
| 1 – Fonte | Scripts SQL do OLTP (`sql/oltp/`) | ✅ | [#2](../../issues/2) |
| 1 – Fonte | Runner de carga com conexão via `.env` | ✅ | [#3](../../issues/3) |
| 1 – Fonte | Ambiente local do OLTP com Docker | ✅ | [#4](../../issues/4) |
| 1 – Fonte | RDS PostgreSQL existente (fora da stack), allowlist de IP e carga por `apply_oltp.py` ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)) | ☁️ | [#6](../../issues/6) |
| 2 – Data lake | Bucket existente (uma pasta por camada), IAM de menor privilégio por prefixo, Glue Data Catalog | ☁️ | [#7](../../issues/7) |
| 3 – Extractor | Lambda RDS → `raw/` (extração incremental, [ADR 0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md)) e promoção validada para o Bronze ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)) | ☁️ | [#8](../../issues/8) |
| 4 – Silver | Limpeza e Data Quality ([regras](docs/data-quality.md)) | ☁️ | [#9](../../issues/9) |
| 5 – Gold | Modelo dimensional (OLAP, [star schema](docs/modelo-dimensional.md)) | ☁️ | [#10](../../issues/10) |
| 6 – Orquestração | Step Functions e agendamento | ☁️ | [#11](../../issues/11) |
| 7 – Consumo | Workgroup Athena, tabelas, views e [consultas de exemplo](docs/queries/README.md) | ☁️ | [#12](../../issues/12) |
| 8 – Observabilidade | Alarmes, SNS, dashboard e AWS Budget ([detalhes](docs/observabilidade.md)) | ☁️ | [#13](../../issues/13) |
| 9 – CI/CD | Deploy com `sam deploy` (o workflow com OIDC do Terraform foi removido); faltam custos medidos e documentação final | 🔄 | [#14](../../issues/14) |
| 9 – CI/CD | Primeiro deploy na AWS (roteiro completo) | ⬜ | [#38](../../issues/38) |

> Regra do projeto: todo PR atualiza esta tabela e a seção "Andamento atual".

## Princípios de desenvolvimento

- Infraestrutura das Lambdas declarada como código (SAM) e reproduzível. O RDS e o bucket ficam fora da stack, e as exceções estão documentadas no [CONTRIBUTING](CONTRIBUTING.md).
- Menor privilégio no IAM e sem credenciais no repositório.
- Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/), entregas em incrementos pequenos e versões SemVer.
- Decisões arquiteturais registradas em ADRs.
- Foco em baixo custo: serviços serverless e guardrails de orçamento e de plano.

## Custos

O projeto roda numa conta no **Free plan**: os créditos pagam o uso, a conta expira em 03/06/2027 (ou quando os créditos acabarem) e **nunca** é convertida para o plano pago ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)). A meta é gastar o mínimo de créditos, com serviços que escalam a zero e sem nada que cobre por hora além do RDS.

| Recurso | Como cobra | Controle |
|---|---|---|
| RDS `db.t4g.micro` (20 GB gp2) | Por hora ligada | Parar fora de uso (`aws rds stop-db-instance`; religa sozinho após 7 dias). Disco fixo em 20 GB, sem autoescala. |
| IPv4 público do RDS | Por hora (~USD 0,005) | Consequência do endpoint público ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)) |
| Lambda, Step Functions, S3, Glue, Athena, CloudWatch | Por uso | Volume de kB; workgroup corta consultas acima de 100 MB |
| S3 Gateway Endpoint | Gratuito | — |
| Secrets Manager (1 segredo) e Interface Endpoint do Secrets Manager | Segredo ao mês; endpoint por hora e por AZ | Já existem na conta; sem NAT Gateway ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)) |

O budget mensal (`monthly_budget_usd`) avisa em 80% do gasto real e 100% do previsto. Os custos medidos entram aqui depois do primeiro deploy ([#38](../../issues/38)).

## Estrutura do repositório

```
.
├── README.md
├── CONTRIBUTING.md # setup (uv, pre-commit), fluxo git, versões e convenções
├── CLAUDE.md       # regras para agentes de código (Free plan, recursos adotados)
├── LICENSE         # MIT
├── img/            # diagrama original do curso
├── sql/oltp/       # scripts de criação e carga do banco de origem (RDS PostgreSQL)
├── sql/aws/        # SQL só do RDS (usuários do Extractor e do engenheiro de dados)
├── sql/athena/     # views do Athena
├── docker/oltp/    # imagem do OLTP local (Postgres + schema e carga embutidos)
├── compose.yaml    # sobe o OLTP local com um comando
├── docs/           # ADRs, Data Quality, modelo dimensional, observabilidade, consultas, volumetria
├── infra/sam/      # template.yaml (SAM) e lambda_extract/ (RDS -> S3, psycopg2 + boto3)
├── iam/            # guardrail do Free plan (policy IAM)
├── src/pipeline/   # código das Lambdas (um pacote, um handler por função) e contratos de dados
├── tests/          # testes automatizados (pytest)
└── scripts/        # apply_oltp.py (carga), rds_acesso_ip.py (IP no RDS), rds_admin.py (bancos e senhas), athena_views.py
```

## Licença

[MIT](LICENSE).
