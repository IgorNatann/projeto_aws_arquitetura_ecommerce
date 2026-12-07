# Skills do Claude Code

Skills que o Claude Code carrega ao trabalhar neste repositório. Cada pasta tem um `SKILL.md`, e o agente lê só a descrição até a skill ser relevante para o pedido.

## Skills do projeto

| Skill | Para quê |
|---|---|
| [`aws-cli-consultor`](aws-cli-consultor/SKILL.md) | Monta e revisa comandos `aws` para operar o ambiente `ecom-dp-dev`: autenticação, Lambdas, Step Functions, data lake, Athena, logs e custos. Classifica cada comando por risco e respeita o Terraform como dono da infraestrutura. |

## Skills da AWS (Agent Toolkit for AWS)

Copiadas sem alteração de [`aws/agent-toolkit-for-aws`](https://github.com/aws/agent-toolkit-for-aws), commit [`5fd8e95`](https://github.com/aws/agent-toolkit-for-aws/tree/5fd8e956af52734bd59d0dc28937f0f08c274c2a/skills/specialized-skills), sob a licença Apache-2.0 ([LICENSE](LICENSE-agent-toolkit-for-aws), [NOTICE](NOTICE-agent-toolkit-for-aws)).

| Skill | Origem | Uso no projeto |
|---|---|---|
| [`aws-step-functions`](aws-step-functions/SKILL.md) | `serverless-skills` | Máquina de estados do pipeline (ASL, Retry/Catch, testes com TestState) |
| [`debugging-lambda-timeouts`](debugging-lambda-timeouts/SKILL.md) | `serverless-skills` | Timeouts das Lambdas Extractor, Bronze, Silver e Gold (VPC, memória, dependências) |
| [`querying-data-lake`](querying-data-lake/SKILL.md) | `analytics-skills` | Consultas no Athena sobre as tabelas Silver e Gold |
| [`exploring-data-catalog`](exploring-data-catalog/SKILL.md) | `analytics-skills` | Inventário dos databases e tabelas do Glue Data Catalog |

As skills gerais da AWS (`aws-iam`, `aws-serverless`, `aws-observability`, `aws-billing-and-cost-management`, `aws-sdk-python-usage`, `signing-in-to-aws` e outras) não são copiadas para cá. Elas são instaladas por usuário, de uma destas formas:

```powershell
aws configure agent-toolkit   # AWS CLI 2.35.0 ou mais recente; instala em ~/.claude/skills
```

ou, no Claude Code, `/plugin install aws-core@claude-plugins-official` (e `aws-data-analytics@claude-plugins-official` para Glue e Athena).

Para atualizar uma skill da AWS copiada aqui, substitua a pasta pela versão de um commit novo do repositório de origem e atualize o hash acima.
