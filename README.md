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
- **Infraestrutura como código:** Terraform 🚧
- **Linguagem e ambiente:** Python 3.12, gerenciado com [uv](https://docs.astral.sh/uv/)
- **Formato de dados:** Parquet 🚧
- **Qualidade e CI:** pre-commit (ruff, sqlfluff, gitleaks, Conventional Commits) e GitHub Actions; pytest 🚧

## Estrutura do repositório

```
.
├── README.md
├── CONTRIBUTING.md # setup (uv, pre-commit), fluxo git e convenções
├── img/            # diagramas de arquitetura
├── sql/oltp/       # scripts de criação e carga do banco de origem (RDS PostgreSQL)
├── docs/           # ADRs e documentação  🚧
├── infra/          # Terraform (bootstrap, módulos, ambientes)  🚧
├── src/            # código das Lambdas (extractor, silver, gold)  🚧
├── tests/          # testes automatizados  🚧
└── scripts/        # utilitários (seed, deploy, destroy)  🚧
```

## Roadmap

- [ ] **Fase 0 – Fundação:** repositório, convenções, pre-commit, state remoto do Terraform
- [ ] **Fase 1 – Fonte:** VPC, RDS PostgreSQL, schema e carga de dados
- [ ] **Fase 2 – Data lake:** buckets S3, IAM de menor privilégio, Glue Data Catalog
- [ ] **Fase 3 – Extractor:** Lambda RDS → Bronze (extração incremental)
- [ ] **Fase 4 – Silver:** limpeza e Data Quality
- [ ] **Fase 5 – Gold:** modelo dimensional (OLAP)
- [ ] **Fase 6 – Orquestração:** Step Functions e agendamento
- [ ] **Fase 7 – Consumo:** workgroup Athena, tabelas, views e consultas de exemplo
- [ ] **Fase 8 – Observabilidade e custo:** alarmes, SNS e AWS Budget
- [ ] **Fase 9 – CI/CD e polimento:** GitHub Actions e documentação final

## Princípios de desenvolvimento

- Infraestrutura 100% como código e reproduzível.
- Menor privilégio no IAM e sem credenciais no repositório.
- Commits no padrão [Conventional Commits](https://www.conventionalcommits.org/) e entregas em incrementos pequenos.
- Decisões arquiteturais registradas em ADRs.
- Foco em baixo custo: serviços serverless e guardrails de orçamento.

## Custos

O projeto roda em conta AWS com Free Tier e créditos. A meta é manter o custo baixo, usando serviços que escalam a zero e destruindo os recursos que cobram por hora (como o RDS) fora das sessões de desenvolvimento. 🚧 Os custos medidos serão documentados aqui.

## Como executar

🚧 Será documentado ao final da Fase 0 (pré-requisitos, bootstrap, deploy e destroy).

## Licença

🚧 A definir.
