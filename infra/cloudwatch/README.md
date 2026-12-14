# CloudWatch

Dashboard `ecom-dp-pipeline`, criado em 14/12/2026 pela CLI a partir de `dashboard-pipeline.json`, fora da stack SAM, como o Step Functions e o agendamento. Levá-lo para o `template.yaml` segue na [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13).

Abrir: [console do CloudWatch](https://us-east-2.console.aws.amazon.com/cloudwatch/home?region=us-east-2#dashboards/dashboard/ecom-dp-pipeline). Abre nos últimos 14 dias, com períodos de 1 dia, porque o pipeline roda uma vez por dia.

## O que mostra

| Linha | Widgets | Fonte |
|---|---|---|
| Orquestração | Execuções com sucesso e com falha de cada máquina no período; duração máxima das execuções | `AWS/States` |
| Saúde das Lambdas | Invocações, erros e throttles por dia (o limite da conta é 10 execuções simultâneas); duração média e máxima por invocação, para comparar com o timeout (300 s na extração e na Gold, 120 s na Silver) | `AWS/Lambda` |
| Dados processados | Silver: linhas lidas do Bronze e gravadas, linhas removidas e campos anulados por tabela. Gold: linhas gravadas por tabela | Métricas EMF próprias, namespace `EcomDataPlatform` ([observabilidade](../../docs/observabilidade.md#métricas-próprias)) |

Cada camada tem uma cor fixa em todo o painel: azul na extração, laranja na Silver e verde-água na Gold. Verde e vermelho ficam só para sucesso e falha. Os widgets de dados usam o maior valor no período: como as tabelas são substituídas a cada execução, o número é o da carga mais recente, salvo se uma carga do período tiver sido maior.

## Custo

Dentro do Free Tier do CloudWatch: 3 dashboards customizados com até 50 métricas cada por mês ([preços](https://aws.amazon.com/cloudwatch/pricing/)). Este é o único da conta e usa 48 métricas. Abrir o dashboard original não cobra `GetMetricData`; compartilhá-lo cobra. O painel não cria métrica: ele só lê as do Lambda e do Step Functions, que são gratuitas, e as 32 métricas EMF que a Silver e a Gold já publicavam ([observabilidade](../../docs/observabilidade.md#métricas-próprias)).

## Alterar

Mude o JSON e aplique; `tests/test_cloudwatch_dashboard.py` confere que as Lambdas existem no template, que as máquinas estão versionadas, que toda tabela da Silver e da Gold tem as métricas e que o painel não passa de 50 métricas.

```powershell
$env:AWS_CLI_FILE_ENCODING = "UTF-8"
aws cloudwatch put-dashboard --dashboard-name ecom-dp-pipeline --dashboard-body file://infra/cloudwatch/dashboard-pipeline.json
```

Sem o `AWS_CLI_FILE_ENCODING`, o AWS CLI no Windows lê o `file://` em cp1252, e os acentos dos títulos aparecem quebrados no console (aconteceu na primeira publicação, em 14/12/2026). Para conferir o que ficou gravado, leia pelo boto3 e compare com o arquivo: a saída de texto do CLI também passa pela cp1252 e engana.

Tabela nova na Silver ou na Gold entra também no dashboard: o teste falha até ela entrar. Se a soma passar de 50 métricas, divida o painel em dois (o limite gratuito é por dashboard).
