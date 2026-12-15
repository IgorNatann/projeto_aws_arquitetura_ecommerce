# Skills do Claude Code

Skills que o Claude Code carrega ao trabalhar neste repositório. Cada pasta tem um `SKILL.md`, e o agente lê só a descrição até a skill ser relevante para o pedido.

## Skills do projeto

| Skill | Para quê |
|---|---|
| [`aws-cli-consultor`](aws-cli-consultor/SKILL.md) | Monta e revisa comandos `aws` para operar o ambiente: autenticação, as três Lambdas, o Step Functions, o data lake e o Athena, logs, alarmes, RDS e custos. Classifica cada comando por risco e respeita o stack SAM (`template.yaml`) como dono da infraestrutura. |
| [`padrao-engenharia-dados`](padrao-engenharia-dados/SKILL.md) | Padrão de desenvolvimento da plataforma: responsabilidade de cada camada, contratos, configuração no lugar de código, idempotência, estrutura de uma Lambda, qualidade de dados, catálogo por DDL, testes, observabilidade e checklist de revisão, com [receitas](padrao-engenharia-dados/references/receitas.md) para as mudanças comuns. |
| [`relatorio-custos`](relatorio-custos/SKILL.md) | Gera e analisa o relatório diário de custos (FinOps) com `scripts/relatorio_custos.py`: gasto por serviço, mês e dia, créditos do Free plan, direcionadores, previsão, anomalias e recomendações, comparando com o dia anterior. Somente leitura; 3 chamadas do Cost Explorer (US$ 0,03) por execução. Explica como agendar no Agendador de Tarefas do Windows. |

## Skills da AWS (Agent Toolkit for AWS)

Copiadas sem alteração de [`aws/agent-toolkit-for-aws`](https://github.com/aws/agent-toolkit-for-aws), commit [`5fd8e95`](https://github.com/aws/agent-toolkit-for-aws/tree/5fd8e956af52734bd59d0dc28937f0f08c274c2a/skills/specialized-skills), sob a licença Apache-2.0 ([LICENSE](LICENSE-agent-toolkit-for-aws), [NOTICE](NOTICE-agent-toolkit-for-aws)).

| Skill | Origem | Uso no projeto |
|---|---|---|
| [`aws-step-functions`](aws-step-functions/SKILL.md) | `serverless-skills` | As máquinas `step-datalake-ingestion` e `step-datalake-sales-gold`, em produção desde 14/12/2026. Ficam **fora da stack SAM**: criadas no console e versionadas como ASL em `infra/stepfunctions/`, com `scripts/stepfunctions_export.py --check` contra o publicado. A skill ajuda em ASL, Retry/Catch e TestState |
| [`debugging-lambda-timeouts`](debugging-lambda-timeouts/SKILL.md) | `serverless-skills` | Timeouts da Lambda de extração, a única na VPC (conexão com o RDS, memória, dependências) |
| [`querying-data-lake`](querying-data-lake/SKILL.md) | `analytics-skills` | Consultas no Athena sobre as três camadas (databases `bronze`, `silver` e `gold`), com as DDLs em `sql/athena/` e as consultas de negócio e de qualidade em `docs/queries/`. O workgroup `primary` não tem local de resultados: pela CLI, passe `--result-configuration` |
| [`exploring-data-catalog`](exploring-data-catalog/SKILL.md) | `analytics-skills` | Inventário do Glue Data Catalog. O catálogo é criado **por DDL** no Athena, com *partition projection*, e não por crawler (o `CreateCrawler` é negado nesta conta) |

As skills gerais da AWS (`aws-iam`, `aws-serverless`, `aws-observability`, `aws-billing-and-cost-management`, `aws-sdk-python-usage`, `signing-in-to-aws` e outras) não são copiadas para cá. Elas são instaladas por usuário, de uma destas formas:

```powershell
aws configure agent-toolkit   # AWS CLI 2.35.0 ou mais recente; instala em ~/.claude/skills
```

ou, no Claude Code, `/plugin install aws-core@claude-plugins-official` (e `aws-data-analytics@claude-plugins-official` para Glue e Athena).

Para atualizar uma skill da AWS copiada aqui, substitua a pasta pela versão de um commit novo do repositório de origem e atualize o hash acima.
