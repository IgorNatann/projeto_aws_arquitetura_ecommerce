# Observabilidade e custo

Tudo em `infra/envs/dev/observability.tf` (alarmes, dashboard e budget) e `orchestration.tf` (tópico SNS).

## Logs

| Origem | Log group | Retenção |
|---|---|---|
| Lambdas | `/aws/lambda/ecom-dp-dev-<função>` | 14 dias (`log_retention_days`) |
| Step Functions | `/aws/vendedlogs/states/ecom-dp-dev-pipeline` (nível `ERROR`, sem dados da execução) | 14 dias |

Os log groups são criados pelo Terraform, então as Lambdas não precisam de `logs:CreateLogGroup` e nada fica com retenção infinita.

## Métricas próprias

A Bronze, a Silver e a Gold publicam métricas no namespace `EcomDataPlatform` por Embedded Metric Format: uma linha JSON no log vira métrica, sem chamada de API. A Bronze publica `ContractViolations` (arquivos do `raw/` fora do contrato, [ADR 0008](adr/0008-zona-de-pouso-raw.md)) e `RowsPromoted` por tabela. A Silver e a Gold publicam as métricas de [Data Quality](data-quality.md).

## Alarmes

Todos notificam o tópico SNS `ecom-dp-dev-alerts`.

| Alarme | Condição |
|---|---|
| `<função>-errors` (4: extractor, bronze, silver, gold) | `Errors >= 1` em 5 minutos em qualquer Lambda (avisa também quando volta ao normal). Uma violação de contrato na Bronze cai aqui, porque a função falha de propósito. |
| `ecom-dp-dev-pipeline-executionsfailed`, `-executionstimedout`, `-executionsaborted` | Qualquer execução do Step Functions nesses estados |
| `ecom-dp-dev-data-quality-failed` | Métrica `DQFailed` da Silver = 1 (quarentena acima do limite) |

Além dos alarmes, o próprio Step Functions publica no SNS a causa da falha ou o caminho do relatório de Data Quality.

## Notificação por e-mail

Defina `alert_email` em `infra/envs/dev/terraform.tfvars` (modelo: `terraform.tfvars.example`, o real é ignorado pelo git). Depois do `apply`, a AWS envia um e-mail de confirmação; a assinatura só vale após o clique no link.

O tópico não usa criptografia SSE: a chave gerenciada `aws/sns` impede que o CloudWatch e o Budgets publiquem nele, e uma chave própria (CMK) custaria USD 1/mês. As mensagens não contêm dados do negócio.

## Dashboard

`ecom-dp-dev` no CloudWatch (link no output `dashboard_url`): execuções do pipeline, erros e duração das Lambdas, quarentena por entidade e linhas gravadas na Gold.

## Budget

`ecom-dp-dev-mensal`: orçamento mensal da conta inteira (`monthly_budget_usd`, padrão USD 10), com alerta em 80% do gasto real e 100% do previsto, para o SNS e o e-mail. O filtro é a conta, e não a tag `Project`, porque filtrar por tag exige ativar *cost allocation tags* no Billing.
