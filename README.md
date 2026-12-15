# Plataforma de Dados E-commerce na AWS

[![CI](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![AWS SAM](https://img.shields.io/badge/AWS-SAM-FF9900?logo=amazonwebservices&logoColor=white)
![AWS Free plan](https://img.shields.io/badge/AWS-Free%20plan-FF9900?logo=amazonwebservices&logoColor=white)

Plataforma de dados **serverless** na AWS, construída como projeto de portfólio de engenharia de dados. Hoje uma Lambda na VPC extrai os dados transacionais de um e-commerce (RDS PostgreSQL) e grava um CSV por tabela no Bronze do data lake (S3). Uma segunda Lambda, a Silver, transforma esse Bronze em Parquet limpo e tipado, com as regras de qualidade em configuração. A infraestrutura é declarada em AWS SAM. Uma terceira Lambda, a Gold, monta um star schema (fatos e dimensões) sobre a Silver, uma tabela por evento, consultável no Athena. Duas máquinas do Step Functions encadeiam extração → Silver → Gold; elas foram criadas no console e são versionadas como ASL em [`infra/stepfunctions/`](infra/stepfunctions/README.md). Um agendamento do EventBridge Scheduler inicia o pipeline todo dia às 00h, e um dashboard do CloudWatch acompanha as execuções, as Lambdas e as linhas por tabela.

> *English summary:* serverless data platform on AWS (Lambda, S3, Step Functions, Athena, Glue). Deployed today: a SAM-managed Lambda inside the VPC reads an e-commerce OLTP database (RDS PostgreSQL) as a read-only user with an RDS IAM auth token (no stored password, no interface endpoint) and lands one CSV per table in the S3 Bronze layer (verified end to end), and a config-driven Silver Lambda (incremental, idempotent, with an Athena-queryable data quality log) turns it into partitioned Parquet. A star-schema Gold Lambda (one table per event, catalog by versioned Athena DDL) is deployed and reconciles with the Silver, and two Step Functions state machines (console-created, exported and versioned as ASL with drift checks) chain extraction, Silver and Gold, started every night by EventBridge Scheduler and monitored on a CloudWatch dashboard. Infrastructure as code with AWS SAM (the console-created RDS and bucket stay outside the stack), a Free plan guardrail, 222 automated tests and 15 architecture decision records.

**Status:**
- **07/12/2026:** primeiro deploy na AWS. A Lambda de extração lê o RDS e grava 5 CSVs no `bronze/` (49 clientes, 30 produtos, 500 pedidos, 1485 itens e 1384 pagamentos).
- **08/12/2026:** a Lambda Silver foi implantada na mesma stack, executada e validada no Athena:
  - 49 clientes, 30 produtos, 1384 pagamentos, 500 pedidos e 1480 itens;
  - 5 itens sem produto removidos e registrados no log de qualidade;
  - nenhuma chave duplicada;
  - uma segunda execução não leu nenhum arquivo.
- A Gold ([modelo](docs/gold_model.md), [ADR 0012](docs/adr/0012-gold-star-schema-em-lambda.md)) está publicada: as 7 tabelas e as 2 views estão no Athena e fecham com a Silver. A orquestração chegou em 14/12 (abaixo).
- **11/12/2026:** teste ponta a ponta com dados novos na origem ([roteiro e resultado](docs/teste-ponta-a-ponta.md)):
  - +500 pedidos no RDS e um pedido alterado de `PENDENTE` para `PAGO`;
  - extração por token IAM, Silver incremental (um arquivo novo por tabela, sem chave duplicada, com o pedido alterado atualizado) e as 7 tabelas da Gold;
  - a `fact_sales` (1870 linhas) fecha com os itens de pedidos pagos da Silver.
- **14/12/2026:** orquestração pelo Step Functions ([máquinas e permissões](infra/stepfunctions/README.md), [resultado](docs/teste-ponta-a-ponta.md#execução-de-14122026-pelo-step-functions)):
  - `step-datalake-ingestion` roda extração → Silver → Gold em 29 s e espera a Gold terminar (`startExecution.sync`);
  - `step-datalake-sales-gold` constrói as 7 tabelas da Gold em paralelo num Map, em 8 s;
  - o EventBridge Scheduler `ecom-dp-ingestao-diaria` inicia a ingestão todo dia às 00h de Brasília ([agendamento](infra/scheduler/README.md)), dentro do Free Tier;
  - o dashboard `ecom-dp-pipeline` do CloudWatch reúne as execuções, a saúde das Lambdas e as linhas por tabela ([painel](infra/cloudwatch/README.md)), também no Free Tier;
  - as máquinas foram criadas no console, como no curso, e ficam fora da stack SAM. A definição e as roles são exportadas para o repositório (`scripts/stepfunctions_export.py`, com `--check` para apontar divergência), e um teste confere transições, Lambdas, permissões e o Map contra o catálogo da Gold;
  - um e-mail avisa quando uma execução falha, dá timeout ou é abortada: regra do EventBridge `ecom-dp-pipeline-falha` → tópico SNS `ecom-dp-alertas` ([`infra/alertas/`](infra/alertas/README.md));
  - 7 alarmes do CloudWatch avisam no mesmo tópico o que só a métrica mostra: erro de qualquer Lambda, throttling, duração perto do timeout, o Scheduler sem conseguir iniciar o pipeline e a Silver removendo mais de 1% dos itens ([`infra/cloudwatch/alarmes.json`](infra/cloudwatch/alarmes.json), [ADR 0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md));
  - o agendamento, o dashboard e os alertas também ficam fora da stack, aplicados pela CLI a partir de arquivos versionados em `infra/`, cada um com o seu teste.

Veja o [roadmap](#roadmap) e os [custos medidos](#custos).

## Destaques técnicos

- **Arquitetura medalhão serverless.** A Lambda de extração grava direto no Bronze. A zona de pouso isolada `raw/` com promoção por **contrato de dados** (schema, linhas e chave) está suspensa ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md), [ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). O código dela saiu na `v0.4.0` e fica no histórico (tag `v0.3.2`).
- **Extração:** a Lambda implantada faz uma extração completa (`SELECT *`) a cada execução. A extração incremental por watermark, com entrega *at-least-once*, está desenhada ([ADR 0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md), proposta); o código antigo também está na tag `v0.3.2`. A Silver já deduplica pela chave.
- **Silver dirigida por configuração.**
  - Um motor genérico lê as regras das 5 tabelas de um `TABLE_CONFIG`.
  - Remover linha é o último recurso: o campo inválido vira nulo e a inconsistência de negócio vira flag (`sem_pagamento`, `pedido_antes_do_cadastro` e outras).
  - Toda remoção e toda anulação vão para um log de qualidade consultável no Athena.
  - A carga é incremental por watermark e idempotente, regravando só as partições afetadas ([regras](docs/data-quality.md), [ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md)).
- **Modelo dimensional** (star schema) com 5 dimensões, 2 fatos e 2 views de performance, tipado pelo contrato `gold.json`, com as DDLs do Athena versionadas e testadas contra ele ([modelo](docs/gold_model.md), [ADR 0012](docs/adr/0012-gold-star-schema-em-lambda.md)).
- **AWS SAM** (`infra/sam/template.yaml`) como infraestrutura das três Lambdas. O RDS e o bucket, que guardam dados reais, ficam fora da stack, então apagá-la nunca apaga dados ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)).
- **Segurança e custo:**
  - IAM de menor privilégio por prefixo do S3;
  - RDS com allowlist de IP. A Lambda de extração entra no RDS com token IAM de 15 minutos, como o usuário só de leitura `etl_reader`, por TLS com `verify-full` e sem senha guardada ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md), implantada em 10/12/2026), e só grava em `bronze/*`. A Silver e a Gold rodam fora da VPC: a Silver só lê `bronze/*` e escreve em `silver/*`, e a Gold só lê `silver/*` e escreve em `gold/*`;
  - sem NAT: o S3 é alcançado por um Gateway Endpoint (gratuito). Não há Interface Endpoint: o do Secrets Manager foi apagado em 10/12/2026, quando a extração passou para a autenticação IAM ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md));
  - um **guardrail IAM** que impede a conta de sair do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md));
  - identidades separadas: o root da conta AWS e o usuário mestre `root` do RDS são só para administração, e o dia a dia usa o usuário IAM `engenheiro-dados-igor` ([quem acessa o quê](docs/acesso-a-conta.md#identidades-em-uso)).
- **Engenharia de software:**
  - 232 testes com pytest, mais 2 de integração ([camadas de validação](#testes-e-validação)), incluindo integração ponta a ponta contra o PostgreSQL 18 em Docker, testes que impedem os configs, os contratos e as DDLs do Athena (Silver e Gold) de divergirem e testes que conferem as máquinas do Step Functions, o agendamento e o dashboard contra o template e os catálogos;
  - pre-commit com ruff, sqlfluff e gitleaks;
  - Conventional Commits e versões SemVer;
  - CI no GitHub Actions (pre-commit, testes das Lambdas, `sam validate --lint` e `sam build`, e smoke test do OLTP) e deploy manual por change set, com role de serviço ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md));
  - [15 ADRs](docs/adr/README.md) com alternativas e consequências.

## Testes e validação

Cada mudança passa por camadas de verificação, da mais barata (no commit, sem AWS) à mais cara (na conta, com dados reais). Nenhum deploy sai sem as anteriores verdes.

| Camada | O que garante | Como | Quando roda |
|---|---|---|---|
| Estática | Estilo, SQL padronizado, nenhum segredo versionado, mensagens de commit no padrão | pre-commit: ruff, sqlfluff, gitleaks, detector de chave privada e Conventional Commits | Em todo commit e no CI |
| Unidade | Cada etapa das Lambdas faz o que promete, com o S3 simulado | pytest com [moto](https://docs.getmoto.org/): motor da Silver (31 testes de limpeza e 19 da Silver), transformações da Gold (22), extração com token IAM e TLS sem Secrets Manager (7), scripts de operação | Em todo push (hook `pre-push`), no CI e antes do deploy |
| Contrato | Config, contrato JSON e DDL do Athena nunca divergem: renomear uma coluna num lugar só quebra o teste | `test_silver_config`, `test_athena_silver_ddl` e `test_athena_gold_ddl` (26 testes) | Idem |
| SQL | Views e consultas de negócio e de qualidade rodam sobre a Gold e a Silver geradas pelos testes, sem conta AWS | DuckDB como "Athena local" (14 testes) | Idem |
| Integração | O pipeline lê o PostgreSQL 18 real, com as inconsistências propositais do OLTP | OLTP em Docker; testes marcados `integration` | No CI (job `oltp-docker`) e localmente com o container no ar |
| Infraestrutura | Template válido, pacote construído, IAM da extração restrito ao `etl_reader` | `sam validate --lint`, `sam build` e testes sobre o `template.yaml` | No CI (job `sam`) e no portão `scripts/pre_deploy.py` |
| Orquestração e observabilidade | As máquinas, o agendamento, o dashboard, o alerta e os alarmes, criados fora da stack, batem com o código: Lambda renomeada ou tabela nova sem passo ou sem gráfico quebra o teste | `test_stepfunctions` (transições, Lambdas, permissões e Map = catálogo da Gold), `test_scheduler`, `test_cloudwatch_dashboard`, `test_alertas` e `test_cloudwatch_alarmes` (30 testes, incluindo o limite gratuito de métricas); `stepfunctions_export.py --check` e `cloudwatch_alarmes.py --check` contra o que está publicado | Em todo push e no CI; o `--check` depois de cada edição no console |
| Deploy | Só muda o que se espera | Change set revisado antes de executar, com role de serviço ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)) | A cada deploy |
| Validação na AWS | As camadas fecham entre si com dados reais | Invocação das Lambdas e conciliação no Athena: Bronze = Silver + log de qualidade, zero chave duplicada, `fact_sales` = itens de pedidos pagos da Silver | Depois de cada deploy e no [teste ponta a ponta](docs/teste-ponta-a-ponta.md) |
| Qualidade em produção | Nenhum dado some em silêncio | Log de qualidade consultável no Athena, flags de negócio e métricas EMF por tabela ([regras](docs/data-quality.md)) | Em toda execução da Silver |

**Números de hoje:** 234 testes (232 sem Docker e 2 de integração), 4 jobs no CI (pre-commit, testes das Lambdas, `sam` e `oltp-docker`), mais a revisão automática do CodeRabbit em cada PR, e o pipeline validado na AWS em 5 rodadas:

| Data | Validação | Resultado |
|---|---|---|
| 07/12/2026 | Primeira extração | 5 CSVs conferidos no S3 contra as contagens do RDS |
| 08/12/2026 | Primeira Silver | Bronze = Silver + 5 itens no log de qualidade, zero chave duplicada; a segunda execução não leu nenhum arquivo (idempotência) |
| 09/12/2026 | Primeira Gold | 7 tabelas e 2 views no Athena, conciliadas com a Silver |
| 11/12/2026 | [Ponta a ponta com dados novos](docs/teste-ponta-a-ponta.md) | +500 pedidos e um pedido alterado na origem: extração por token IAM, Silver incremental (1 arquivo por tabela, 1000 pedidos e 1000 chaves, pedido alterado atualizado) e `fact_sales` = 1870 itens pagos |
| 14/12/2026 | [Pelo Step Functions](docs/teste-ponta-a-ponta.md#execução-de-14122026-pelo-step-functions) | Gold sozinha em 8,4 s e ingestão completa (extração → Silver → Gold) em 29,3 s, com os mesmos números de 11/12. As 2 execuções disparadas antes, com o RDS ainda subindo, falharam na extração por timeout de conexão, como esperado |

## Arquitetura

**Região:** US East (Ohio), `us-east-2`. **Conta:** Free plan, que nunca é convertido para o plano pago.

### Arquitetura atual

![Arquitetura atual da plataforma: VPC com RDS, Lambda de extração com autenticação IAM e endpoint S3, S3 com bronze, silver e gold, Lambdas Silver e Gold, Athena, IAM, Glue, orquestração com EventBridge Scheduler, Step Functions e regra do EventBridge, observabilidade com CloudWatch (logs, dashboard e alarmes) e SNS por e-mail, SAM, GitHub Actions e Docker](img/arquitetura-atual.png)

Linha cheia é o que está **implantado e validado** (07 a 14/12/2026): RDS, Lambda de extração com autenticação IAM ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)), o Gateway Endpoint do S3, as Lambdas Silver e Gold (fora da VPC), o bucket com `bronze/`, `silver/` e `gold/`, o Glue com os databases `bronze`, `silver` e `gold`, o Athena e o IAM com o guardrail. Desde 14/12/2026 o diagrama mostra também a **orquestração** (EventBridge Scheduler às 00h → Step Functions → regra do EventBridge para a execução que falha) e a **observabilidade** completa (CloudWatch com logs, métricas EMF, dashboard e 7 alarmes → SNS → e-mail), criadas pela CLI e versionadas em `infra/` ([ADR 0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)). Linha tracejada é o **planejado**: hoje só o consumo por uma ferramenta de BI. O diagrama editável está em [`img/arquitetura-atual.svg`](img/arquitetura-atual.svg).

A Lambda de extração, declarada em `infra/sam/template.yaml`, roda na VPC do RDS, entra no banco como `etl_reader` com token IAM ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)) e grava `bronze/<tabela>/<tabela>_AAAAMMDD_HHMMSS.csv` pelo Gateway Endpoint do S3. A zona de pouso `raw/` e a promoção por contrato ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)) estão suspensas. O RDS e o bucket foram criados pelo console, junto ao curso, e continuam fora da stack SAM ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)).

### Painel do pipeline (CloudWatch)

![Dashboard ecom-dp-pipeline no CloudWatch: execuções e duração do Step Functions, invocações, erros, throttles e duração das três Lambdas, e linhas por tabela da Silver e da Gold](docs/evidencias/24-cloudwatch-dashboard.png)

O dashboard `ecom-dp-pipeline` ([`infra/cloudwatch/`](infra/cloudwatch/README.md)), em 14/12/2026, com 14 dias:
- **Orquestração:** 1 ingestão com sucesso e 2 com falha, as disparadas com o RDS ainda subindo, e 2 execuções da Gold com sucesso.
- **Saúde das Lambdas:** os 2 erros da extração são essas duas falhas; nenhum throttle.
- **Dados processados:** as linhas lidas e gravadas por tabela, os 10 itens removidos na Silver e as 7 tabelas da Gold.

Cada camada tem uma cor fixa: azul na extração, laranja na Silver e verde-água na Gold. Cabe no Free Tier do CloudWatch: 48 métricas, contra 50 por dashboard.

### Diagrama original do curso (referência)

![Arquitetura original da plataforma de dados: RDS, Lambda Extractor, S3 Bronze, Silver e Gold, Athena, Step Functions, IAM, Glue, CloudWatch e SNS](img/data_plataform_architecture.png)

O desenho de referência do curso. Ele **não mostra** o que o projeto passou a usar: a **VPC** com o **Gateway Endpoint** do S3 (sem NAT), a **autenticação IAM do RDS**, o **CloudFormation / SAM** e, fora da AWS, **Docker**, **GitHub Actions** e **pre-commit**. Todas essas peças estão no diagrama atual acima.

### Camadas

| Camada | Serviço | Responsabilidade |
|---|---|---|
| Fonte | RDS PostgreSQL 18 (`database-erp-postgres-rds-pipeline`) | Banco transacional do e-commerce; endpoint público restrito por allowlist de IP |
| Extração ✅ | Lambda `lambda_extract_bronze` (VPC padrão) | Lê o RDS como `etl_reader`, com token IAM, e grava um CSV por tabela, sem transformação |
| Pouso (raw) ⏸ | S3 `amnz-s3-datalake-ecommerce/raw/` | Suspenso: isolado na bucket policy, com promoção por contrato ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md)) |
| Bronze ✅ | S3 `…/bronze/` | Destino atual da Lambda de extração: dados brutos em CSV, `s3:PutObject` só em `bronze/*` |
| Silver ✅ | Lambda `lambda_silver` (fora da VPC) + S3 `…/silver/` | Limpeza, tipagem, deduplicação, flags de negócio e log de qualidade, com regras em configuração e carga incremental ([ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md)) |
| Gold ✅ | Lambda `lambda_gold` (fora da VPC) + S3 `…/gold/` | Star schema (5 dimensões e 2 fatos), uma tabela por evento ([ADR 0012](docs/adr/0012-gold-star-schema-em-lambda.md)) |
| Consumo ✅ | Athena | Consultas SQL sobre a Gold, 2 views de performance e as consultas das perguntas de negócio |
| Orquestração 🔄 | Step Functions, EventBridge Scheduler | Encadeia extração → Silver → Gold (a Gold com as 7 tabelas em paralelo) e inicia o pipeline todo dia às 00h; fora da stack SAM e versionados em `infra/` até a [#11](../../issues/11) |
| Governança | IAM, Glue Data Catalog | Controle de acesso (inclui o guardrail do Free plan) e catálogo de metadados |
| Observabilidade 🔄 | CloudWatch, EventBridge, SNS | Logs com 14 dias (Silver e Gold), métricas EMF por tabela, o dashboard `ecom-dp-pipeline`, o e-mail de falha do pipeline (EventBridge → SNS) e 7 alarmes do CloudWatch no mesmo tópico ✅ ([ADR 0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)); AWS Budget ⬜ |

## Stack

- **Cloud:** AWS (Lambda, S3, RDS PostgreSQL (autenticação IAM), Secrets Manager (só para administração), CloudFormation, IAM, CloudWatch (Logs, métricas EMF e dashboard), Athena, Glue Data Catalog por DDL, Step Functions e EventBridge Scheduler; as máquinas, o agendamento e o dashboard ficam fora da stack SAM, versionados em `infra/`). SNS para o alerta de falha por e-mail, também fora da stack
- **Infraestrutura como código:** AWS SAM / CloudFormation (`infra/sam/template.yaml`; `sam validate --lint`, `sam build`, `sam deploy`)
- **Linguagem e ambiente:** Python 3.12, gerenciado com [uv](https://docs.astral.sh/uv/)
- **Ambiente local:** Docker e Docker Compose (OLTP simulado em PostgreSQL 18, a mesma versão do RDS)
- **Lambda de extração (`src/pipeline/lambda_extract_bronze/`):** `psycopg2-binary` 2.9.10 (driver PostgreSQL, empacotado pelo `sam build` via `requirements.txt`), `boto3` (já vem no runtime Python 3.12 da Lambda: S3 e o token IAM do RDS) e as bibliotecas padrão `csv`, `io`, `json` e `logging`. Gera o token IAM, conecta por TLS com o `global-bundle.pem` do RDS e grava CSV no S3.
- **Lambda Silver (`src/pipeline/lambda_extract_silver/`: `silver.py` + `silver_config.py`):** pandas e pyarrow da layer gerenciada AWS SDK for pandas 3.18.0; grava Parquet (snappy) particionado por `year`/`month`
- **Lambda Gold (`src/pipeline/lambda_transform_gold/`: `catalog.py`, `transform.py` e `storage.py`):** a mesma layer; monta as 5 dimensões e os 2 fatos, uma tabela por evento `{"table": ...}`, e grava Parquet tipado pelo contrato `gold.json`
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
| [0008](docs/adr/0008-zona-de-pouso-raw.md) | Zona de pouso `raw/` isolada e promoção por contrato (suspensa pela 0009) |
| [0009](docs/adr/0009-sam-no-lugar-do-terraform.md) | AWS SAM no lugar do Terraform |
| [0010](docs/adr/0010-protecoes-e-pausa-do-rds.md) | Proteções do RDS pela CLI e pausa diária |
| [0011](docs/adr/0011-silver-dirigida-por-configuracao.md) | Silver dirigida por configuração, incremental e com log de qualidade |
| [0012](docs/adr/0012-gold-star-schema-em-lambda.md) | Gold em star schema numa Lambda, uma tabela por evento |
| [0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md) | Deploy com role de serviço do CloudFormation e transformação do SAM local |
| [0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md) | Autenticação IAM do RDS na extração, no lugar do Secrets Manager (implantada em 10/12/2026) |
| [0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md) | Alertas: fato vira regra do EventBridge, medida vira alarme do CloudWatch, num tópico SNS só (implantada em 14/12/2026) |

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
- **Primeiro deploy concluído (07/12/2026).** A stack `ecom-dp-extract` (Lambda e role, via SAM) leu o RDS e gravou 5 CSVs no `bronze/`, conferidos no S3. O RDS, o bucket, o segredo e o Interface Endpoint do Secrets Manager já existiam e ficam fora da stack.
- **Troca para SAM:** o Terraform foi removido (a tag `pre-sam` guarda o estado anterior) e a infraestrutura é o `infra/sam/template.yaml` ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)).
- **Silver implantada (08/12/2026):**
  - A Lambda `lambda_silver`, dirigida por configuração ([ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md)), foi testada localmente (moto e OLTP no Docker) e entrou na stack por `sam deploy`.
  - O change set teve só 3 inclusões (função, role e log group com 14 dias); a extração não mudou.
  - Cada Lambda tem uma pasta em `src/pipeline/` (`lambda_extract_bronze/` e `lambda_extract_silver/`).
  - As 6 tabelas `silver` foram criadas no Athena pelas DDLs de `sql/athena/silver/`.
  - **Primeira execução:** 5,9 s, com 215 MB de memória.
  - **Validação no Athena:**
    - Bronze = Silver + linhas no log de qualidade;
    - nenhuma chave duplicada;
    - flags em pedidos: 11 `sem_pagamento`, 194 `pedido_antes_do_cadastro` e 1 `desconto_maior_que_total`;
    - uma segunda execução sem arquivo novo não mudou nada ([#9](../../issues/9)).
- **Orquestração (14/12/2026):** Step Functions criado no console e versionado em [`infra/stepfunctions/`](infra/stepfunctions/README.md), com agendamento diário às 00h pelo EventBridge Scheduler ([`infra/scheduler/`](infra/scheduler/README.md)); levá-los para o SAM continua na [#11](../../issues/11).
- **Observabilidade (14/12/2026):** dashboard `ecom-dp-pipeline` no CloudWatch, aplicado pela CLI e versionado em [`infra/cloudwatch/`](infra/cloudwatch/README.md) ([painel](#painel-do-pipeline-cloudwatch)).
- **Alerta de falha (14/12/2026):** execução do Step Functions com falha, timeout ou abortada vira e-mail, por uma regra do EventBridge e um tópico SNS ([`infra/alertas/`](infra/alertas/README.md)).
- **Alarmes do CloudWatch (14/12/2026):** 7 alarmes, 8 das 10 métricas gratuitas, no tópico do alerta. Aplicados por `scripts/cloudwatch_alarmes.py`, com `--check` ([`infra/cloudwatch/alarmes.json`](infra/cloudwatch/alarmes.json)). A diferença entre EventBridge, Scheduler, alarmes, dashboard e SNS está no [ADR 0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md).
- **Sem infraestrutura ainda:** o AWS Budget ([#13](../../issues/13)). A extração incremental e a promoção por contrato saíram do código na `v0.4.0` (histórico na tag `v0.3.2`).
- **Bronze consultável (08/12/2026):** 5 tabelas externas no database `bronze` do Glue, criadas por DDL no Athena (`sql/athena/bronze/`). O **Glue Crawler está bloqueado na conta** (`CreateCrawler` retorna *Account is denied access*, também para o root), então o catálogo é mantido por DDL. Cada execução da Lambda grava arquivos novos e a tabela lê todos, de modo que reextrair duplica as linhas na Bronze. A Silver deduplica. Em 14/12 cada tabela tinha 7 arquivos, de extrações entre 07 e 14/12.
- **Custo medido (último levantamento, 07/12):** US$ 2,26 de uso bruto de 01 a 07/12, todo coberto por créditos; sobram US$ 157,56 ([detalhes](#custos)).
- **Falta:**
  - o acesso do dia a dia sem o `root` ([#37](../../issues/37));
  - a retenção do log group da extração e um alerta de orçamento ([#13](../../issues/13));
  - levar as máquinas do Step Functions e o agendamento para o SAM ([#11](../../issues/11)).

**Melhorias de arquitetura** identificadas na retrospectiva de 08/12 (autenticação IAM do RDS, Gold em SQL no Athena, Iceberg, orquestração e outras): [`docs/melhorias-futuras.md`](docs/melhorias-futuras.md).

Legenda: ✅ concluído · ☁️ código pronto e validado localmente, falta aplicar na AWS (nenhum item hoje) · 🔄 em andamento · ⬜ pendente. O detalhe de cada item está nas [issues](../../issues).

| Fase | Item | Status | Issue |
|---|---|---|---|
| 0 – Fundação | Tooling: uv, pre-commit, CI, convenções | ✅ | [#1](../../issues/1) |
| 0 – Fundação | ADRs: arquitetura medalhão, ambientes, SAM ([`docs/adr/`](docs/adr/README.md)) | ✅ | [#20](../../issues/20) |
| 0 – Fundação | Bootstrap do Terraform removido: o SAM não precisa de state remoto ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)) | ✅ | [#5](../../issues/5) |
| 0 – Fundação | Usuário IAM e guardrail do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)) prontos; falta tirar o `root` do dia a dia (na conta e no banco), apagar a access key do root e criar os usuários do banco ([identidades](docs/acesso-a-conta.md#identidades-em-uso)) | 🔄 | [#37](../../issues/37) |
| 1 – Fonte | Scripts SQL do OLTP (`sql/oltp/`) | ✅ | [#2](../../issues/2) |
| 1 – Fonte | Runner de carga com conexão via `.env` | ✅ | [#3](../../issues/3) |
| 1 – Fonte | Ambiente local do OLTP com Docker | ✅ | [#4](../../issues/4) |
| 1 – Fonte | RDS PostgreSQL existente (fora da stack), allowlist de IP e carga por `apply_oltp.py` ([ADR 0007](docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)) | ✅ | [#6](../../issues/6) |
| 2 – Data lake | Bucket existente (uma pasta por camada), IAM de menor privilégio por prefixo e databases `bronze` (5 tabelas), `silver` (6 tabelas) e `gold` (7 tabelas e 2 views) no Glue ✅ | ✅ | [#7](../../issues/7) |
| 3 – Extractor | Lambda RDS → `bronze/` (CSV, extração completa) implantada via SAM e validada no S3 ✅. Extração incremental ([ADR 0005](docs/adr/0005-extracao-incremental-e-layout-do-bronze.md)) e promoção por contrato ([ADR 0008](docs/adr/0008-zona-de-pouso-raw.md), suspensa) ⬜ | ✅ | [#8](../../issues/8) |
| 4 – Silver | Lambda Silver dirigida por configuração, com log de qualidade ([regras](docs/data-quality.md), [ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md)), implantada via SAM, executada e validada no Athena em 08/12 | ✅ | [#9](../../issues/9) |
| 5 – Gold | Star schema ([modelo](docs/gold_model.md), [ADR 0012](docs/adr/0012-gold-star-schema-em-lambda.md)): Lambda `lambda_gold` com 5 dimensões e 2 fatos, DDLs em [`sql/athena/gold/`](sql/athena/gold/), publicada em 09/12 e conciliada com a Silver ✅ | ✅ | [#10](../../issues/10) |
| 6 – Orquestração | Step Functions e agendamento | 🔄 Máquinas e agendamento às 00h desde 14/12 (versionados, fora do SAM); falta levar ao SAM | [#11](../../issues/11) |
| 7 – Consumo | Consulta à Bronze no Athena ✅ (DDLs em [`sql/athena/bronze/`](sql/athena/bronze/)); views e [consultas das perguntas de negócio](docs/queries/README.md) sobre a Gold, testadas no DuckDB e rodando no Athena ✅ | ✅ | [#12](../../issues/12) |
| 8 – Observabilidade | Log groups da Silver e da Gold com 14 dias e métricas EMF ✅; dashboard pela CLI ✅ (14/12, [`infra/cloudwatch/`](infra/cloudwatch/README.md)); e-mail de falha do pipeline por EventBridge e SNS e 7 alarmes do CloudWatch ✅ (14/12, [`infra/alertas/`](infra/alertas/README.md), [ADR 0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)); AWS Budget ⬜ ([detalhes](docs/observabilidade.md)) | 🔄 | [#13](../../issues/13) |
| 9 – CI/CD | Primeiro deploy na AWS: Lambda de extração via `sam deploy` e custos medidos ([custos](docs/custos.md)) | ✅ | [#38](../../issues/38) |
| 9 – CI/CD | Segundo deploy: Lambda Silver na mesma stack, change set só com inclusões | ✅ | [#9](../../issues/9) |
| 9 – CI/CD | Terceiro deploy: Lambda Gold, com role de serviço e change set traduzido localmente ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)) | ✅ | [#10](../../issues/10) |
| 9 – CI/CD | `sam validate --lint` e `sam build` no CI ✅; deploy pelo GitHub (OIDC) ⬜ | 🔄 | [#14](../../issues/14) |
| Custos | RDS com disco fixo, proteção contra exclusão e pausa diária ([ADR 0010](docs/adr/0010-protecoes-e-pausa-do-rds.md)) ✅; autenticação IAM do RDS e Interface Endpoint apagado em 10/12 ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)), ~US$ 21,9 por mês a menos ✅ | ✅ | [#46](../../issues/46) |

> Regra do projeto: todo PR atualiza esta tabela e a seção "Andamento atual".

## Evidências

Os prints dos deploys (stack, Lambda, execução, S3, custos e créditos) e do dashboard do CloudWatch ficam em [`docs/evidencias/`](docs/evidencias/README.md), com a lista do que capturar e os cuidados com segredos e com o ID da conta.

## Princípios de desenvolvimento

- Infraestrutura das Lambdas declarada como código (SAM) e reproduzível. O RDS e o bucket ficam fora da stack, e as exceções estão documentadas no [CONTRIBUTING](CONTRIBUTING.md).
- Menor privilégio no IAM e sem credenciais no repositório.
- Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/), entregas em incrementos pequenos e versões SemVer.
- Decisões arquiteturais registradas em ADRs.
- Foco em baixo custo: serviços serverless e guardrails de orçamento e de plano.

## Custos

O projeto roda numa conta no **Free plan**: os créditos pagam o uso, a conta expira em 03/06/2027 (ou quando os créditos acabarem) e **nunca** é convertida para o plano pago ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)). A meta é gastar o mínimo de créditos.

### Custo medido (primeiro deploy)

Detalhe do custo do deploy, de uma execução e da infraestrutura ligada: [`docs/custos.md`](docs/custos.md).

Cost Explorer, de 01 a 07/12/2026. Os dados atrasam até 24 h, então o dia do deploy ainda está incompleto. O uso bruto foi de **US$ 2,26**, abatido por **US$ 2,26** de créditos, e o líquido foi **US$ 0**. Em 07/12 restavam **US$ 157,56** de créditos.

| Serviço | Uso bruto (USD) | O que explica |
|---|---|---|
| RDS | 1,79 | `db.t4g.micro` e 20 GB gp2, ligado desde 04/12 (cerca de US$ 0,024 por hora) |
| VPC | 0,47 | IPv4 público do RDS (US$ 0,005 por hora) e Interface Endpoint do Secrets Manager (3 AZs, US$ 0,01 por hora cada, criado em 07/12) |
| S3 | 0,0006 | 190 KB de CSV e poucas requisições |
| Secrets Manager | 0,00002 | 1 segredo, 1 leitura por execução |
| Lambda | 0 | Dentro do nível gratuito: uma invocação de 1,0 s faturados a 512 MB (cerca de 0,5 GB-s) |

### Projeção mensal

Estimativa com preço de lista e 730 horas por mês, mantendo tudo ligado. O endpoint foi apagado em 10/12/2026 ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)):

| Item | Como cobra | USD por mês |
|---|---|---|
| Interface Endpoint do Secrets Manager | 3 AZs × US$ 0,01 por hora | ~21,9 → **0** (apagado em 10/12) |
| RDS `db.t4g.micro` com 20 GB | Por hora ligada | ~17,4 |
| IPv4 público do RDS | US$ 0,005 por hora | ~3,7 |
| Secrets Manager | Por segredo | 0,40 |
| Lambdas (extração, Silver e Gold), S3, Athena, CloudWatch Logs | Por uso; a Silver e a Gold ficam fora da VPC e não somam custo por hora | centavos |
| Step Functions, EventBridge Scheduler e dashboard do CloudWatch | Free Tier: ~750 de 4.000 transições, ~30 de 14 milhões de invocações e 1 de 3 dashboards (48 de 50 métricas) | 0 |
| **Total** | | **~43 → ~21** (−51%) |

- Até 10/12, o maior item era o **Interface Endpoint**, e não o RDS. Ele existia porque a Lambda roda na VPC e precisava alcançar o Secrets Manager sem NAT. Com a autenticação IAM, a Lambda gera o token localmente e não precisa mais dele.
- No ritmo de ~US$ 43 por mês, US$ 157,56 durariam cerca de 3,7 meses, antes da expiração de 03/06/2027. A ~US$ 21 por mês, os créditos cobrem o projeto até a expiração.
- **Aplicado ([ADR 0010](docs/adr/0010-protecoes-e-pausa-do-rds.md)):** o RDS é parado ao fim de cada dia de trabalho (`aws rds stop-db-instance`; religa sozinho após 7 dias), tem disco fixo em 20 GB (sem autoescala) e proteção contra exclusão.
- **Aplicado em 10/12/2026 ([#46](../../issues/46), [ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)):** a extração entra no RDS com autenticação IAM, e o Interface Endpoint, que não pausava, foi apagado.
- O S3 Gateway Endpoint é gratuito. Não há NAT Gateway.
- O AWS Budget que o Terraform criava foi removido junto com ele, e hoje não há alerta de orçamento (pendente).

## Estrutura do repositório

```
.
├── README.md
├── CONTRIBUTING.md # setup (uv, pre-commit), fluxo git, versões e convenções
├── SECURITY.md     # como reportar vulnerabilidades e o que o repositório expõe
├── CLAUDE.md       # regras para agentes de código (Free plan, recursos adotados)
├── LICENSE         # MIT
├── img/            # diagrama atual (svg editável e png) e o original do curso
├── sql/oltp/       # scripts de criação e carga do banco de origem (RDS PostgreSQL)
├── sql/aws/        # SQL só do RDS (usuários do Extractor e do engenheiro de dados)
├── sql/athena/     # DDLs do Athena (bronze/, silver/, gold/) e views
├── docker/oltp/    # imagem do OLTP local (Postgres + schema e carga embutidos)
├── compose.yaml    # sobe o OLTP local com um comando
├── docs/           # ADRs, Data Quality, modelo dimensional, observabilidade, consultas, volumetria, teste ponta a ponta, evidências
├── infra/sam/      # template.yaml (SAM): as três Lambdas, roles e log groups
├── infra/stepfunctions/ # ASL e roles das máquinas criadas no console (export com --check)
├── infra/scheduler/     # agendamento das 00h e a role dele, aplicados pela CLI
├── infra/cloudwatch/    # dashboard ecom-dp-pipeline (CLI) e alarmes (scripts/cloudwatch_alarmes.py)
├── infra/alertas/       # regra do EventBridge e tópico SNS do e-mail de falha
├── iam/            # guardrail do Free plan e policies da role de serviço do deploy
├── src/pipeline/   # lambda_extract_bronze/ (RDS -> S3), lambda_extract_silver/ (Silver), lambda_transform_gold/ (Gold), limpeza e contratos
├── tests/          # testes automatizados (pytest)
└── scripts/        # apply_oltp.py (carga), rds_acesso_ip.py (IP no RDS), rds_admin.py (bancos e senhas), athena_views.py, pre_deploy.py e sam_deploy.py (deploy), stepfunctions_export.py, cloudwatch_alarmes.py, relatorio_custos.py
```

## Licença

[MIT](LICENSE).
