# Plataforma de Dados E-commerce na AWS

[![CI](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/actions/workflows/ci.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![AWS SAM](https://img.shields.io/badge/AWS-SAM-FF9900?logo=amazonwebservices&logoColor=white)
![AWS Free plan](https://img.shields.io/badge/AWS-Free%20plan-FF9900?logo=amazonwebservices&logoColor=white)

Pipeline de dados **serverless** que leva os dados de um ERP de e-commerce (RDS PostgreSQL) até um **star schema consultável no Athena**, passando pelas camadas Bronze, Silver e Gold de um data lake no S3. Roda sozinho todo dia às 00h, avisa por e-mail quando algo falha e custa frações de centavo por execução.

> **English summary:** serverless data platform on AWS. Three Lambdas move an e-commerce OLTP database (RDS PostgreSQL) through a Bronze/Silver/Gold data lake on S3 into an Athena star schema. Extraction uses an RDS IAM auth token as a read-only user (no stored password, no NAT, no interface endpoint); the Silver is config-driven, incremental and idempotent, with every removed or nulled value logged in an Athena-queryable data quality table; the Gold reconciles with the Silver row for row. Step Functions chains the layers, EventBridge Scheduler runs them nightly, and CloudWatch alarms plus an EventBridge rule send failures to SNS email. Infrastructure as code with AWS SAM, 234 tests, CI on GitHub Actions, 15 ADRs, all inside the AWS Free plan.

## Em números

| | |
|---|---|
| **35 s** | da extração no RDS à Gold atualizada, numa execução do Step Functions |
| **17** | problemas de qualidade da origem mapeados na análise exploratória e tratados na Silver |
| **0** | chaves duplicadas e linhas perdidas sem registro: Bronze = Silver + log de qualidade |
| **234** | testes automatizados, com 4 jobs no CI a cada PR |
| **15** | decisões de arquitetura (ADRs), com alternativas e consequências |
| **~US$ 21/mês** | com o RDS ligado 24 h. O pipeline em si custa frações de centavo por execução; o resto é o banco de origem, pausado ao fim do dia |

Projeto de portfólio de engenharia de dados, construído a partir do curso "Engenharia de Dados: Pipeline de Dados Básico na AWS" (Alura) e levado além dele: infraestrutura como código, autenticação sem senha, qualidade de dados rastreável, 234 testes automatizados e 15 decisões de arquitetura registradas ([o que mudou em relação ao curso](docs/curso-vs-projeto.md)).

## O problema

O ERP de origem tem os problemas de um sistema real: datas em texto e em formatos ambíguos, 4 formas de pagamento escritas de 11 jeitos, pedidos pagos sem registro de pagamento, CPFs com dígito verificador inválido, itens sem produto. A [análise exploratória](docs/eda/eda-bronze-2026-12-07.md) catalogou 17 desses achados.

O objetivo é entregar à área de negócio uma base **confiável e auditável** para responder perguntas como estas, cada uma com a sua consulta versionada e testada ([consultas](docs/queries/README.md)):

- Qual o tamanho do negócio: pedidos, clientes, receita e ticket médio?
- Como a receita evolui mês a mês, e qual canal cresce ou cai?
- Quais produtos e clientes concentram receita e margem?
- Quais meses vendem mais? Fim de semana ou dia útil?

## Arquitetura

![Arquitetura da plataforma: VPC com RDS, Lambda de extração com autenticação IAM e endpoint S3, S3 com bronze, silver e gold, Lambdas Silver e Gold, Athena, IAM, Glue, orquestração com EventBridge Scheduler, Step Functions e regra do EventBridge, observabilidade com CloudWatch (logs, dashboard e alarmes) e SNS por e-mail, SAM, GitHub Actions e Docker](img/arquitetura-atual.png)

Região `us-east-2`, numa conta no Free plan. Diagrama editável em [`img/arquitetura-atual.svg`](img/arquitetura-atual.svg); o desenho original do curso está em [`img/data_plataform_architecture.png`](img/data_plataform_architecture.png).

**Como os dados andam:**

1. **Extração → Bronze.** A Lambda `lambda_extract_bronze`, dentro da VPC, entra no RDS como o usuário só de leitura `etl_reader`, com um token IAM de 15 minutos e TLS com verificação do certificado. Grava um CSV por tabela em `bronze/`, pelo Gateway Endpoint do S3 (sem NAT).
2. **Silver.** A `lambda_silver`, fora da VPC, lê só os arquivos novos (watermark), limpa, tipa e deduplica conforme as regras de um `TABLE_CONFIG`, e grava Parquet particionado com upsert. Tudo o que é removido ou anulado vai para um log de qualidade consultável.
3. **Gold.** A `lambda_gold` monta o star schema (5 dimensões e 2 fatos), uma tabela por evento; o Step Functions constrói as 7 em paralelo.
4. **Consumo.** O Athena consulta as três camadas pelo Glue Data Catalog, com as DDLs versionadas e *partition projection* (sem crawler).
5. **Orquestração e alertas.** O EventBridge Scheduler inicia a máquina `step-datalake-ingestion` às 00h. Uma execução que falha vira e-mail (regra do EventBridge → SNS), e 7 alarmes do CloudWatch avisam no mesmo tópico o que só a métrica mostra: erro, throttling, duração perto do timeout ou a Silver removendo itens demais ([ADR 0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)).

| Camada | Serviço | Saída |
|---|---|---|
| Fonte | RDS PostgreSQL 18 | 5 tabelas do ERP: clientes, produtos, pedidos, itens e pagamentos |
| Bronze | Lambda na VPC + S3 | CSV bruto por tabela e por extração: a fonte da verdade para reprocessar sem tocar no ERP |
| Silver | Lambda + S3 | 5 tabelas em Parquet com nomes de negócio, flags e o `data_quality_log` |
| Gold | Lambda + S3 | `dim_date`, `dim_customer`, `dim_product`, `dim_canal`, `dim_pagamento`, `fact_sales`, `fact_inventory` e 2 views de performance ([modelo](docs/gold_model.md)) |
| Consumo | Athena + Glue Data Catalog | Consultas de negócio e de qualidade |
| Orquestração | Step Functions + EventBridge Scheduler | Extração → Silver → Gold, todo dia às 00h |
| Observabilidade | CloudWatch + EventBridge + SNS | Dashboard, métricas EMF por tabela, 7 alarmes e e-mail de falha |

### O pipeline em execução

Execução de 15/12/2026, iniciada no Step Functions: extração (8,7 s) → Silver (16,9 s) → Gold (9,7 s), 35 s no total. A Gold constrói as 7 tabelas em paralelo num Map, em 7,9 s.

| Ingestão: extração → Silver → Gold | Gold: 7 tabelas em paralelo |
|---|---|
| ![Grafo da execução da máquina step-datalake-ingestion no Step Functions, com os passos lambda_bronze, lambda_silver_teste e StartExecution da Gold concluídos com êxito](docs/evidencias/25-step-functions-ingestao.png) | ![Grafo da execução da máquina step-datalake-sales-gold, com o Map MapTables e a Lambda lambda_gold concluídos com êxito](docs/evidencias/26-step-functions-gold.png) |

**O que sai no Athena**, na mesma execução:

- **Receita mensal** ([consulta](docs/queries/gold/02_receita_mensal.sql), [resultado](docs/evidencias/27-athena-receita-mensal.csv)): 635 pedidos pagos e R$ 5,5 milhões de receita líquida entre 2023 e 2024, com pico em outubro de 2023 (R$ 493 mil). Os 2 pedidos que aparecem em janeiro e março de 2023, fora do período gerado, têm data ambígua na origem (`01/09/2023` pode ser 9 de janeiro ou 1º de setembro) e saem da Silver com a flag `data_ambigua`, em vez de serem descartados em silêncio.
- **Log de qualidade** ([consulta](docs/queries/silver/01_log_qualidade.sql), [resultado](docs/evidencias/28-athena-log-qualidade.csv)): o que a Silver tirou ou anulou nesta execução.

| Tabela | Etapa | Campo | Ação | Linhas |
|---|---|---|---|---:|
| `itens_pedido` | `drop_null_fk` | `id_produto` | linha removida | 10 |
| `pagamentos` | `format_validation` | `valor` | campo anulado (valor negativo) | 1 |
| `pedidos` | `format_validation` | `valor_total` | campo anulado (valor negativo) | 1 |

### Painel do pipeline

![Dashboard ecom-dp-pipeline no CloudWatch: execuções e duração do Step Functions, invocações, erros, throttles e duração das três Lambdas, e linhas por tabela da Silver e da Gold](docs/evidencias/24-cloudwatch-dashboard.png)

O dashboard `ecom-dp-pipeline` reúne as execuções do Step Functions, a saúde das três Lambdas e as linhas lidas, gravadas e removidas por tabela ([`infra/cloudwatch/`](infra/cloudwatch/README.md)). Mais capturas em [`docs/evidencias/`](docs/evidencias/README.md).

## Destaques técnicos

- **Qualidade de dados rastreável.** Remover linha é o último recurso: o campo inválido vira nulo e a inconsistência de negócio vira flag (`sem_pagamento`, `pedido_antes_do_cadastro`, `desconto_maior_que_total`...). Cada remoção e cada anulação ficam no `data_quality_log`, com tabela, etapa e motivo ([regras](docs/data-quality.md)).
- **Silver dirigida por configuração.** Um motor genérico, sem nome de tabela no código, aplica as regras declaradas no `silver_config.py`. A carga é incremental por watermark e idempotente: reprocessar não duplica, e uma linha alterada na origem é atualizada ([ADR 0011](docs/adr/0011-silver-dirigida-por-configuracao.md)).
- **Contratos que não divergem.** Config, contrato JSON e DDL do Athena são testados entre si: renomear uma coluna num lugar só quebra o CI antes de quebrar uma consulta.
- **Segurança sem senha.** A extração usa autenticação IAM do RDS: nenhuma senha no código nem no Secrets Manager, usuário só de leitura e TLS `verify-full` ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)). Cada Lambda só enxerga os prefixos do S3 da sua camada, e um guardrail IAM impede a conta de sair do Free plan ([ADR 0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md)).
- **Infraestrutura como código.** As Lambdas, roles e log groups estão no AWS SAM. O RDS e o bucket, que guardam dados, ficam fora da stack: apagá-la nunca apaga dados ([ADR 0009](docs/adr/0009-sam-no-lugar-do-terraform.md)). O que nasceu no console (Step Functions) é exportado para o repositório, com um `--check` que aponta divergência.
- **Custo como requisito.** A troca do Secrets Manager pela autenticação IAM eliminou o Interface Endpoint, o maior item da conta, e cortou o custo mensal pela metade. A Silver e a Gold rodam fora da VPC, e o pipeline cabe no Free Tier do Step Functions, do Scheduler e do CloudWatch ([custos](docs/custos.md)).

## Testes e validação

Cada mudança passa por camadas de verificação, da mais barata (no commit, sem AWS) à mais cara (na conta, com dados reais):

| Camada | O que garante | Como |
|---|---|---|
| Estática | Estilo, SQL padronizado, nenhum segredo versionado | pre-commit: ruff, sqlfluff, gitleaks e Conventional Commits |
| Unidade | Cada etapa das Lambdas faz o que promete | pytest com o S3 simulado pelo [moto](https://docs.getmoto.org/) |
| Contrato | Config, contrato e DDL nunca divergem | Testes cruzados entre `silver_config.py`, `silver.json`, `gold.json` e as DDLs |
| SQL | As views e as consultas rodam sobre a Silver e a Gold geradas nos testes | DuckDB como "Athena local" |
| Integração | O pipeline lê um PostgreSQL 18 real, com as inconsistências do ERP | OLTP em Docker, no CI |
| Infraestrutura | Template válido e IAM restrito | `sam validate --lint`, `sam build` e testes sobre o template |
| Orquestração | Máquinas, agendamento, dashboard e alarmes batem com o código | Testes sobre os arquivos de `infra/` e `--check` contra o publicado |
| Deploy | Só muda o que se espera | Change set revisado antes de executar, com role de serviço ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)) |
| AWS | As camadas fecham entre si com dados reais | Conciliação no Athena ([teste ponta a ponta](docs/teste-ponta-a-ponta.md)) |

**Validado na AWS** com +500 pedidos novos e um pedido alterado na origem: a Silver leu só os arquivos novos, ficou com 1000 pedidos e 1000 chaves, atualizou o pedido alterado sem duplicá-lo, e a `fact_sales` fechou com os 1870 itens de pedidos pagos. Pelo Step Functions, a ingestão completa leva de 29 a 35 s, e a Gold, com 7 tabelas em paralelo, cerca de 8 s.

## Como usei IA neste projeto

Desenvolvi com o Claude Code como par de programação e tratei o contexto do agente como parte da engenharia, versionado e revisado como o resto do código.

**O que a IA fez:** escreveu e refatorou código e testes a partir das minhas especificações, consultou a documentação da AWS e montou comandos da CLI. Ela trabalha dentro de regras que eu escrevi:

- **[`CLAUDE.md`](CLAUDE.md):** o que o agente não pode quebrar: a conta nunca sai do Free plan, o SAM é dono das Lambdas e o que fica fora da stack muda só pelos arquivos de `infra/`, nenhuma senha aparece na tela e nenhum deploy acontece sem change set revisado.
- **3 skills escritas para este projeto** ([`.claude/skills/`](.claude/skills/README.md)):
  - `aws-cli-consultor` classifica cada comando da AWS por risco (leitura, operação, mutação, destrutivo) antes de rodar, e manda cada mudança de infraestrutura para o lugar certo: o template, para o que o SAM gerencia, ou os arquivos e scripts de `infra/`, para o que fica fora da stack;
  - `padrao-engenharia-dados` codifica o padrão da plataforma, com o porquê de cada regra e um checklist de revisão;
  - `relatorio-custos` gera o relatório diário de custos (FinOps) a partir do Cost Explorer.
- **4 skills oficiais da AWS** ([Agent Toolkit for AWS](https://github.com/aws/agent-toolkit-for-aws)), fixadas num commit e com a licença Apache-2.0.

**O que eu decidi:** a arquitetura e cada troca de rumo, registradas com alternativas e consequências nos [ADRs](docs/adr/README.md). Por exemplo, trocar, na Lambda de extração, a senha do Secrets Manager pela autenticação IAM do RDS ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)), medindo o custo antes e depois, e anular o campo inválido em vez de apagar a linha ([regras de qualidade](docs/data-quality.md)).

**Como revisei:** todo PR passa pelo CI (pre-commit, 234 testes, `sam validate --lint`); antes de cada deploy, leio o change set; depois, valido na conta, conciliando as camadas no Athena ([teste ponta a ponta](docs/teste-ponta-a-ponta.md)).

## Decisões de arquitetura

| ADR | Decisão |
|---|---|
| [0002](docs/adr/0002-arquitetura-medalhao-serverless.md) | Arquitetura medalhão serverless |
| [0003](docs/adr/0003-ambientes-local-docker-e-aws.md) | Ambientes separados: local (Docker) e AWS |
| [0006](docs/adr/0006-conta-free-plan-e-acesso-iam.md) | Conta sempre no Free plan e acesso por usuário IAM |
| [0009](docs/adr/0009-sam-no-lugar-do-terraform.md) | AWS SAM no lugar do Terraform |
| [0010](docs/adr/0010-protecoes-e-pausa-do-rds.md) | Proteções do RDS e pausa diária |
| [0011](docs/adr/0011-silver-dirigida-por-configuracao.md) | Silver dirigida por configuração, incremental e com log de qualidade |
| [0012](docs/adr/0012-gold-star-schema-em-lambda.md) | Gold em star schema numa Lambda, uma tabela por evento |
| [0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md) | Deploy com role de serviço e transformação do SAM local |
| [0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md) | Autenticação IAM do RDS no lugar do Secrets Manager |
| [0015](docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md) | Fato vira regra do EventBridge, medida vira alarme do CloudWatch |

Índice completo, com as decisões substituídas: [`docs/adr/`](docs/adr/README.md).

## Lições do projeto

- **O custo mora no que fica ligado, não no que executa.** Uma execução custa cerca de um milionésimo do mês de infraestrutura. O maior item da conta não era o banco, e sim o Interface Endpoint que a Lambda usava para buscar a senha; trocar a senha por autenticação IAM eliminou os dois problemas ([ADR 0014](docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)).
- **A Bronze é o seguro do pipeline.** Guardar o dado bruto de cada extração permite reprocessar a Silver e a Gold sem voltar ao ERP, e prova o que a origem tinha naquele momento.
- **Apagar dado esconde problema.** Anular o campo, marcar a flag e registrar no log mantém a base auditável: o negócio vê quantos pedidos pagos não têm pagamento, em vez de eles sumirem.
- **Restrição de conta muda o desenho.** O Glue Crawler é bloqueado nesta conta, então o catálogo nasceu de DDL versionada com *partition projection*, o que acabou mais previsível. O `sam deploy` falha com a credencial do `aws login`, o que levou à transformação local do template e à role de serviço ([ADR 0013](docs/adr/0013-deploy-com-role-de-servico-e-traducao-local.md)).
- **O que nasce no console também precisa de código.** As máquinas do Step Functions foram criadas no console, como no curso, mas são exportadas para o repositório e testadas, para que o que está publicado e o que está versionado não se afastem.

## Próximos passos

Ficaram fora do escopo do curso e estão descritos, com ganho e custo, em [melhorias futuras](docs/melhorias-futuras.md): levar o Step Functions e o agendamento para o SAM, alerta de orçamento (AWS Budget), deploy pelo GitHub Actions com OIDC, extração incremental, Gold em SQL no Athena e Silver em Apache Iceberg.

## Como executar

Pré-requisitos: [uv](https://docs.astral.sh/uv/) e Docker. O ambiente local não precisa de conta AWS.

```powershell
uv sync                                     # ambiente e dependências
docker compose up -d --build --wait         # ERP local: PostgreSQL 18 com 49 clientes, 30 produtos e 500 pedidos
uv run pytest                               # testes unitários (moto) e de integração (Docker)
uv run pytest -m "not integration"          # só os que não precisam do Docker
docker compose down -v                      # destrói o container e zera os dados
```

O ambiente local (`.env.local`, Docker) e o da AWS (`.env`, RDS) ficam separados, e o runner `scripts/apply_oltp.py` só fala com o banco do arquivo escolhido ([ADR 0003](docs/adr/0003-ambientes-local-docker-e-aws.md)). O deploy na AWS, a autenticação e o fluxo de contribuição estão no [CONTRIBUTING](CONTRIBUTING.md); o modelo do ERP e as inconsistências propositais, em [`sql/oltp/README.md`](sql/oltp/README.md).

## Estrutura do repositório

```
.
├── src/pipeline/   # lambda_extract_bronze/, lambda_extract_silver/, lambda_transform_gold/, limpeza e contratos
├── infra/sam/      # template.yaml (SAM): as três Lambdas, roles e log groups
├── infra/stepfunctions/ # ASL e roles das máquinas criadas no console (export com --check)
├── infra/scheduler/     # agendamento das 00h, aplicado pela CLI
├── infra/cloudwatch/    # dashboard e alarmes
├── infra/alertas/       # regra do EventBridge e tópico SNS do e-mail de falha
├── iam/            # guardrail do Free plan e policies da role de deploy
├── sql/oltp/       # criação e carga do ERP de origem
├── sql/athena/     # DDLs (bronze/, silver/, gold/) e views
├── docs/           # ADRs, qualidade de dados, modelo da Gold, consultas, custos, EDA, histórico
├── tests/          # pytest
├── scripts/        # carga do OLTP, deploy, acesso ao RDS, export do Step Functions, alarmes, custos
├── docker/oltp/ e compose.yaml  # ERP local
├── CONTRIBUTING.md # setup, fluxo git, versões e convenções
├── SECURITY.md     # como reportar vulnerabilidades e o que o repositório expõe
└── CLAUDE.md       # regras para agentes de código
```

A construção, dia a dia, com cada deploy e validação, está no [histórico do projeto](docs/historico.md).

## Licença

[MIT](LICENSE).
