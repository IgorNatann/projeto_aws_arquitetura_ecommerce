# Observabilidade e custo

> **Status:** parte implantada e parte em desenho.
> - **Implantado (08 e 09/12/2026):**
>   - os log groups `/aws/lambda/lambda_silver` e `/aws/lambda/lambda_gold`, declarados no template com 14 dias de retenção;
>   - as métricas EMF da Silver e da Gold, publicadas a cada execução.
> - **Implantado (14/12/2026):** o dashboard `ecom-dp-pipeline`, pela CLI e fora da stack ([`infra/cloudwatch/`](../infra/cloudwatch/README.md)), e o e-mail de falha do pipeline: regra do EventBridge `ecom-dp-pipeline-falha` → tópico SNS `ecom-dp-alertas` ([`infra/alertas/`](../infra/alertas/README.md)).
> - **Desenho:** os alarmes do CloudWatch e o budget, e levar o dashboard e os alertas, entram no `template.yaml` junto com o Step Functions ([#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13)).
>   - No desenho com Terraform, removido na [ADR 0009](adr/0009-sam-no-lugar-do-terraform.md), esses recursos já eram declarados. A tag `pre-sam` guarda as definições, com o prefixo `ecom-dp-dev-` nos nomes.
>   - A prioridade e o custo estão em [melhorias futuras](melhorias-futuras.md#1-alerta-de-orçamento-e-alarmes).

## Logs

| Origem | Log group | Retenção | Situação |
|---|---|---|---|
| Lambda de extração | `/aws/lambda/lambda_extract_bronze` | Infinita (criado pela própria Lambda) | Implantado; declarar no template com 14 dias está pendente |
| Lambda Silver | `/aws/lambda/lambda_silver` | 14 dias (`AWS::Logs::LogGroup` no template) | Implantado |
| Lambda Gold | `/aws/lambda/lambda_gold` | 14 dias (`AWS::Logs::LogGroup` no template) | Implantado |
| Step Functions | `/aws/vendedlogs/states/<máquina de estados>`, nível `ERROR`, sem dados da execução | 14 dias | Desenho |

Os log groups novos nascem no template. Assim as Lambdas não precisam de `logs:CreateLogGroup`, e nada fica com retenção infinita.

## Métricas próprias

As métricas usam o Embedded Metric Format (`pipeline.metrics`), no namespace `EcomDataPlatform`: uma linha JSON no log vira métrica, sem chamada de API.

| Lambda | Métricas | Dimensões | Situação |
|---|---|---|---|
| Silver | `FilesRead`, `RowsBronze`, `RowsRemoved`, `FieldsNullified`, `RowsSilver` | `Layer`, `Entity` (tabela Silver) | Implantado |
| Gold | `RowsGold` (linhas gravadas) | `Layer`, `Entity` (tabela Gold) | Implantado |
| Extração | Nenhuma. O log registra as linhas gravadas por tabela | — | — |

O significado de cada métrica da Silver está em [Data Quality](data-quality.md).

## Alarmes (desenho)

Todos notificam o tópico SNS `ecom-dp-alertas`, que já existe.

| Alarme | Condição |
|---|---|
| `<função>-errors`, um por Lambda (extração, Silver e Gold) | `Errors >= 1` em 5 minutos. Avisa também quando volta ao normal |
| Execução do Step Functions com falha, timeout ou abortada | Qualquer execução nesses estados. **Implantado em 14/12/2026** como regra do EventBridge, e não como alarme ([`infra/alertas/`](../infra/alertas/README.md)) |
| Qualidade da Silver | `RowsRemoved` ou `FieldsNullified` acima de um limite por tabela, a definir com o histórico das execuções |

A Silver não falha por causa de dados ruins. Ela anula o campo, cria a flag ou remove a linha e registra no log de qualidade ([ADR 0011](adr/0011-silver-dirigida-por-configuracao.md)). Por isso, o alarme de qualidade olha as métricas, e não os erros da função.

## Notificação por e-mail

Hoje o tópico e a assinatura são criados pela CLI, e o e-mail entra só no `aws sns subscribe` ([`infra/alertas/`](../infra/alertas/README.md)). Quando forem para o template, o e-mail entra como parâmetro (`AlertEmail`, via `sam deploy --parameter-overrides`). Nos dois casos, ele nunca é versionado. Depois do deploy, a AWS envia um e-mail de confirmação, e a assinatura só vale depois do clique no link.

O tópico não usa criptografia SSE:
- a chave gerenciada `aws/sns` impede que o CloudWatch e o Budgets publiquem nele;
- uma chave própria (CMK) custaria US$ 1 por mês;
- as mensagens não contêm dados do negócio.

## Dashboard

O dashboard `ecom-dp-pipeline` está no ar desde 14/12/2026, criado pela CLI e versionado em [`infra/cloudwatch/`](../infra/cloudwatch/README.md), fora da stack SAM. Ele mostra:
- as execuções e a duração das duas máquinas do Step Functions;
- as invocações, os erros, os throttles e a duração das três Lambdas;
- as linhas lidas, gravadas e removidas e os campos anulados por tabela da Silver;
- as linhas gravadas por tabela da Gold.

Cabe no Free Tier: 48 métricas, contra 50 por dashboard e 3 dashboards gratuitos. Levá-lo para o template segue na #13, junto com os alarmes.

## Budget (desenho)

Um orçamento mensal da conta inteira, com alerta por e-mail em 50%, 80% e 100% de um teto, por exemplo US$ 45 ([melhorias futuras](melhorias-futuras.md#1-alerta-de-orçamento-e-alarmes)).
- O filtro é a conta, e não a tag `Project`, porque filtrar por tag exige ativar *cost allocation tags* no Billing.
- O desenho com Terraform usava US$ 10, com alerta em 80% do gasto real e em 100% do previsto. Ficou baixo para os ~US$ 43 por mês da infraestrutura ligada ([custos](custos.md)).
