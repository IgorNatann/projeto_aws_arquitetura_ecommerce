# Observabilidade e custo

> **Status:** desenho de referência. Alarmes, dashboard, budget e tópico SNS eram declarados no Terraform, removido na [ADR 0009](adr/0009-sam-no-lugar-do-terraform.md) (a tag `pre-sam` guarda as definições). Ainda não existem no `template.yaml`; entram à medida que as Lambdas e o Step Functions forem adicionados à stack.
>
> **Já implantado (08/12/2026):**
> - o log group `/aws/lambda/lambda_silver`, declarado no template com 14 dias de retenção;
> - as métricas EMF da Silver (`FilesRead`, `RowsBronze`, `RowsRemoved`, `FieldsNullified` e `RowsSilver`, no namespace `EcomDataPlatform`), que aparecem no CloudWatch a partir da primeira execução.
>
> O log group da extração ainda tem retenção infinita ([#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13)).

## Logs

| Origem | Log group | Retenção |
|---|---|---|
| Lambdas | `/aws/lambda/ecom-dp-dev-<função>` | 14 dias (`log_retention_days`) |
| Step Functions | `/aws/vendedlogs/states/ecom-dp-dev-pipeline` (nível `ERROR`, sem dados da execução) | 14 dias |

Os log groups serão criados pelo template (`AWS::Logs::LogGroup`), então as Lambdas não precisam de `logs:CreateLogGroup` e nada fica com retenção infinita.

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

Passe o e-mail como parâmetro do template (`AlertEmail`, via `sam deploy --parameter-overrides`; nunca versionado). Depois do deploy, a AWS envia um e-mail de confirmação; a assinatura só vale após o clique no link.

O tópico não usa criptografia SSE: a chave gerenciada `aws/sns` impede que o CloudWatch e o Budgets publiquem nele, e uma chave própria (CMK) custaria USD 1/mês. As mensagens não contêm dados do negócio.

## Dashboard

`ecom-dp-dev` no CloudWatch (link no output `dashboard_url`): execuções do pipeline, erros e duração das Lambdas, quarentena por entidade e linhas gravadas na Gold.

## Budget

`ecom-dp-dev-mensal`: orçamento mensal da conta inteira (`monthly_budget_usd`, padrão USD 10), com alerta em 80% do gasto real e 100% do previsto, para o SNS e o e-mail. O filtro é a conta, e não a tag `Project`, porque filtrar por tag exige ativar *cost allocation tags* no Billing.
