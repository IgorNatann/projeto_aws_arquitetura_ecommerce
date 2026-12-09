# Relatório de custos AWS: 09/12/2026

Conta `aws_free_tier` (Free plan), região `us-east-2`. Gerado por `scripts/relatorio_custos.py` em 2026-12-09T23:12:27+00:00 (UTC). Valores em USD, custo **bruto** (antes dos créditos) salvo indicação.

Fontes: **[CE]** Cost Explorer, **[FP]** Free plan (`freetier`), **[BG]** AWS Budgets, **[INV]** inventário (`rds`, `ec2`, `logs`), **[CALC]** cálculo do script sobre as outras fontes, **[PL]** preço de lista (estimativa).

## 1. Resumo executivo

| Indicador | Valor | Fonte |
|---|---:|---|
| Gasto bruto desde o início | US$ 6,09 | CE |
| Créditos aplicados | -US$ 6,09 | CE |
| Valor líquido (fatura) | US$ 0,00 | CE |
| Créditos restantes | US$ 153,27 | FP |
| Expiração do Free plan | 03/06/2027 | FP |
| Média diária (5 dias fechados) | US$ 0,55 | CE + CALC |
| Tendência | sem histórico suficiente (menos de 14 dias fechados) | CALC |
| Gasto bruto no mês até ontem | US$ 6,09 | CE |
| Projeção do mês (linear) | US$ 18,77 | CALC |
| Projeção do mês (previsão do CE) | indisponível | CE |
| Custo fixo com tudo ligado 24 h | US$ 39,53/mês | INV + PL |
| Créditos acabam em (cenário pessimista) | 04/04/2027 (~116 dias a US$ 1,32/dia) | FP + CALC |
| Alertas | 8 | CALC |

### Destaques

<!-- destaques: escritos depois da geracao (skill relatorio-custos) -->
Primeiro relatório. A conta tem custo desde 03/12/2026 e o primeiro commit do projeto é de 04/12/2026.

1. **Pico de requisições `LIST` no S3 em 08/12: US$ 2,14, 35% de tudo o que foi gasto.** Uma consulta do Cost Explorer por operação (Apêndice C) mostra **428.274 requisições `ListBucket`** só nesse dia [CE]. Não é volume de dados: o bucket `amnz-s3-datalake-ecommerce` tinha 156 objetos e ~580 KB no fim de 08/12 (métricas `NumberOfObjects` e `BucketSizeBytes` do CloudWatch, gratuitas). Também não foram as Lambdas, que somam 5 invocações no mês [FP]. A origem não está identificada: o CloudTrail sem trail pago não registra `ListBucket` (evento de dados). Suspeita: algum processo local listando o bucket em laço (script, notebook, extensão de IDE ou leitura com curinga). Se o pico se repetir todo dia, ele custa ~US$ 64 por mês e zera os créditos em ~44 dias (~22/01/2027) [CALC].
2. **Os créditos acabam antes do fim do Free plan se tudo ficar ligado.** Com RDS, IPv4 e endpoint ligados 24 h (US$ 39,53 por mês [INV + PL]), os US$ 153,27 [FP] acabam em ~04/04/2027, dois meses antes da expiração (03/06/2027). No Free plan, a conta é encerrada quando os créditos acabam ou o prazo expira, o que vier primeiro ([ADR 0006](../adr/0006-conta-free-plan-e-acesso-iam.md)). A média de 5 dias (US$ 0,55/dia) ainda não reflete o endpoint, que existe desde 07/12 às 19:47 UTC.
3. **O Interface Endpoint do Secrets Manager é o maior custo fixo:** US$ 0,72 por dia [CE], US$ 21,90 por mês, 55% do custo fixo [INV + PL]. Não pausa. Deixá-lo em uma AZ economiza US$ 14,60 por mês ([#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46)).
4. **Parar o RDS não para a cobrança do IPv4.** Em 08/12, com o RDS parado das 02:03 às 12:08 UTC, o IPv4 cobrou o dia inteiro: US$ 0,05 como `PublicIPv4:IdleAddress` e US$ 0,07 como `InUseAddress` [CE]. O IP é um Elastic IP gerenciado pelo RDS (`ServiceManaged: rds` [INV]) e fica alocado com a instância parada. O [`docs/custos.md`](../custos.md) e a [ADR 0010](../adr/0010-protecoes-e-pausa-do-rds.md) dizem o contrário e precisam ser corrigidos: a pausa economiza só a instância (US$ 0,016 por hora).
5. **A pausa diária do RDS rodou uma noite só.** Ela aconteceu em 08/12 (economia de ~US$ 0,16 na instância [CE]). Na coleta de 09/12 o RDS estava `available` [INV], sem evento de parada depois de 08/12 12:08 UTC.
6. **Há orçamento configurado, ao contrário do que diz o `docs/custos.md`.** O budget `Cost Budget DataRetail` é de US$ 10 por mês, sem créditos, com alertas de 85% e 100% do real e de 100% do previsto [BG]. O gasto real é de US$ 6,73 (67,3%), e a projeção linear do mês (US$ 18,77) passa do limite: o alerta deve disparar ainda em dezembro.
7. **Créditos:** US$ 153,27 restantes [FP]. O Cost Explorer aplicou US$ 6,09 até 08/12 e o budget mostra US$ 6,73 até 09/12. Somando restante e gasto, o crédito inicial foi de ~US$ 160 (inferência [CALC], sem fonte direta). Em 07/12 restavam US$ 157,56 ([`docs/custos.md`](../custos.md)), então US$ 4,29 foram consumidos em dois dias, metade deles no pico do S3.

**Próximos passos, em ordem:** (1) acompanhar o S3 no relatório de 10/12. Se o pico se repetir, ativar o log de acesso do bucket (só o armazenamento dos logs é cobrado; exige autorização) para achar a origem. (2) Decidir o #46 (endpoint em 1 AZ). (3) Retomar a pausa noturna do RDS. (4) Corrigir o trecho sobre o IPv4 no `docs/custos.md` e na ADR 0010.

#### Apêndice C: investigação manual deste relatório

Além das chamadas do script (Apêndice A), foram feitas estas consultas. Só a primeira é cobrada (US$ 0,01). **Total do dia: 4 requisições ao Cost Explorer = US$ 0,04.**

```powershell
# Custo do S3 por operação em 07 e 08/12 (Cost Explorer, US$ 0,01)
# filtro.json: {"And":[{"Dimensions":{"Key":"SERVICE","Values":["Amazon Simple Storage Service"]}},{"Dimensions":{"Key":"RECORD_TYPE","Values":["Usage"]}}]}
aws ce get-cost-and-usage --region us-east-1 --time-period Start=2026-12-07,End=2026-12-10 --granularity DAILY --metrics UnblendedCost UsageQuantity --group-by Type=DIMENSION,Key=OPERATION --filter file://filtro.json
# Objetos e tamanho do bucket (CloudWatch, métricas diárias gratuitas do S3)
aws cloudwatch get-metric-statistics --namespace AWS/S3 --metric-name NumberOfObjects --dimensions Name=BucketName,Value=amnz-s3-datalake-ecommerce Name=StorageType,Value=AllStorageTypes --start-time 2026-12-01T00:00:00Z --end-time 2026-12-10T00:00:00Z --period 86400 --statistics Average --region us-east-2
aws cloudwatch get-metric-statistics --namespace AWS/S3 --metric-name BucketSizeBytes --dimensions Name=BucketName,Value=amnz-s3-datalake-ecommerce Name=StorageType,Value=StandardStorage --start-time 2026-12-01T00:00:00Z --end-time 2026-12-10T00:00:00Z --period 86400 --statistics Average --region us-east-2
# Eventos de gerenciamento do S3 (CloudTrail Event history, gratuito; não inclui ListBucket)
aws cloudtrail lookup-events --region us-east-2 --lookup-attributes AttributeKey=EventSource,AttributeValue=s3.amazonaws.com --start-time 2026-12-07T00:00:00Z --end-time 2026-12-09T12:00:00Z --max-results 50
# Dono do IPv4 público do RDS
aws ec2 describe-addresses --region us-east-2 --query "Addresses[].{dono:ServiceManaged,associado:AssociationId}"
# Métricas de faturamento no CloudWatch: lista vazia (o alerta de faturamento não está ativado)
aws cloudwatch list-metrics --namespace AWS/Billing --region us-east-1
# Alertas configurados no budget
aws budgets describe-notifications-for-budget --account-id <conta> --budget-name "Cost Budget DataRetail" --region us-east-1
```

## 2. Período e método

- **Período:** 01/12/2026 a 08/12/2026 (fim exclusivo 09/12/2026). O Cost Explorer atrasa até 24 h: o último dia pode estar incompleto e fica fora da média diária.
- **Métrica:** `UnblendedCost` sem os registros `Credit` e `Refund` (custo bruto). Os créditos vêm de outra chamada, agrupada por `RECORD_TYPE`.
- **Média diária:** dias fechados a partir do primeiro dia com custo, até 7. **Projeção linear:** gasto do mês + média x 23 dias restantes. **Créditos:** restantes / custo diário, em três ritmos (seção 8).
- **Anomalia:** dia (ou direcionador) acima de 1,5x a média dos dias fechados anteriores e mais de US$ 0,10 acima dela; serviço novo; orçamento acima de 85,0%; nível gratuito previsto acima de 80,0%; créditos acabando antes da expiração.
- **Custo desta coleta:** 3 requisições ao Cost Explorer = US$ 0,03. As demais fontes são gratuitas.

## 3. Custo por serviço

| Serviço | Custo bruto [CE] | % do total |
|---|---:|---:|
| Amazon Relational Database Service | US$ 2,34 | 38,4% |
| Amazon Simple Storage Service | US$ 2,14 | 35,2% |
| Amazon Virtual Private Cloud | US$ 1,52 | 25,0% |
| AWS Cost Explorer | US$ 0,07 | 1,1% |
| AWS Secrets Manager | US$ 0,02 | 0,3% |
| Amazon Athena | US$ 0,0014 | 0,0% |
| AWS Step Functions | US$ 0,00 | 0,0% |
| **Total** | **US$ 6,09** | 100,0% |

## 4. Custo por mês

| Mês | Bruto [CE] | Créditos [CE] | Líquido [CE] |
|---|---:|---:|---:|
| 2026-12 | US$ 6,09 | -US$ 6,09 | US$ 0,00 |

## 5. Custo por dia

| Dia | Total [CE] | RDS instância (hora) | Interface Endpoint (hora) | IPv4 público | RDS disco | Outros |
|---|---:|---:|---:|---:|---:|---:|
| 01/12/2026 | US$ 0,00 | US$ 0,00 | US$ 0,00 | US$ 0,00 | US$ 0,00 | US$ 0,00 |
| 02/12/2026 | US$ 0,00 | US$ 0,00 | US$ 0,00 | US$ 0,00 | US$ 0,00 | US$ 0,00 |
| 03/12/2026 | US$ 0,26 | US$ 0,18 | US$ 0,00 | US$ 0,05 | US$ 0,03 | US$ 0,0003 |
| 04/12/2026 | US$ 0,57 | US$ 0,38 | US$ 0,00 | US$ 0,12 | US$ 0,07 | US$ 0,0002 |
| 05/12/2026 | US$ 0,58 | US$ 0,38 | US$ 0,00 | US$ 0,12 | US$ 0,07 | US$ 0,0024 |
| 06/12/2026 | US$ 0,58 | US$ 0,38 | US$ 0,00 | US$ 0,12 | US$ 0,07 | US$ 0,0028 |
| 07/12/2026 | US$ 0,76 | US$ 0,38 | US$ 0,15 | US$ 0,12 | US$ 0,07 | US$ 0,03 |
| 08/12/2026 (parcial) | US$ 3,33 | US$ 0,22 | US$ 0,72 | US$ 0,12 | US$ 0,07 | US$ 2,20 |

Colunas do meio: direcionadores que cobram por hora (seção 6). Fonte: [CE].

```mermaid
xychart-beta
    title "Custo bruto diário (US$) [CE]"
    x-axis ["01/12", "02/12", "03/12", "04/12", "05/12", "06/12", "07/12", "08/12"]
    y-axis "US$"
    bar [0.0000, 0.0000, 0.2625, 0.5698, 0.5806, 0.5810, 0.7627, 3.3336]
```

## 6. Direcionadores de custo

| Direcionador | Cobra por hora | Acumulado [CE] | % do total |
|---|---|---:|---:|
| S3 requisições Tier 1 (PUT, LIST) | não | US$ 2,14 | 35,2% |
| RDS instância (hora) | sim | US$ 1,93 | 31,6% |
| Interface Endpoint (hora) | sim | US$ 0,87 | 14,3% |
| IPv4 público | sim | US$ 0,65 | 10,7% |
| RDS disco | sim | US$ 0,40 | 6,6% |
| AWS Cost Explorer | não | US$ 0,07 | 1,1% |
| AWS Secrets Manager | não | US$ 0,02 | 0,3% |
| RDS outros (backup, I/O) | não | US$ 0,0092 | 0,2% |
| Amazon Athena | não | US$ 0,0014 | 0,0% |
| S3 requisições Tier 2 (GET) | não | US$ 0,0003 | 0,0% |
| S3 armazenamento e outros | não | US$ 0,00 | 0,0% |
| Interface Endpoint (dados) | não | US$ 0,00 | 0,0% |
| AWS Step Functions | não | US$ 0,00 | 0,0% |

**Inventário agora e custo fixo estimado** [INV + PL]:

| Recurso | US$/mês com 24 h ligado | Regra de preço |
|---|---:|---|
| RDS `database-erp-postgres-rds-pipeline` (db.t4g.micro, available) | US$ 11,68 | US$ 0,016/h enquanto ligado; parado não cobra |
| RDS disco 20 GB gp2 | US$ 2,30 | US$ 0,115/GB-mês, cobra mesmo parado |
| IPv4 público (1, gerenciado por rds) | US$ 3,65 | US$ 0,005/h por IP, em uso ou ocioso |
| Interface Endpoint `com.amazonaws.us-east-2.secretsmanager` (3 AZ) | US$ 21,90 | US$ 0,01/h por AZ, não pausa |
| **Total** | **US$ 39,53** |  |

Liga e desliga do RDS nos 7 dias anteriores [INV]: 2026-12-04 21:34 UTC DB instance restarted; 2026-12-04 21:35 UTC DB instance created; 2026-12-08 02:03 UTC DB instance stopped; 2026-12-08 12:08 UTC DB instance restarted; 2026-12-08 12:08 UTC DB instance started.

## 7. Free plan e nível gratuito

- **Plano [FP]:** FREE / ACTIVE; créditos restantes US$ 153,27; expira em 03/06/2027.
- **Orçamento [BG]** 'Cost Budget DataRetail' (MONTHLY, sem créditos): gasto real US$ 6,73 de US$ 10,00 (67,3%).

| Serviço | Tipo de uso | Uso no mês | Previsto | Limite | % previsto | Tipo |
|---|---|---:|---:|---:|---:|---|
| AWS Key Management Service | KMS-Requests | 192 | 661 | 20.000 Requests | 3,3% | Always Free |
| AWS Service Catalog | USE2-SC-API-Calls | 4,00 | 13,78 | 1.000 API Calls | 1,4% | Always Free |
| AmazonCloudWatch | CW:MetricMonitorUsage | 0,0336 | 0,1157 | 10,00 Metrics | 1,2% | Always Free |
| AmazonCloudWatch | DataProcessing-Bytes | 0,0133 | 0,0457 | 5,00 GB | 0,9% | Always Free |
| AWS Glue | Catalog-Request | 266 | 916 | 1.000.000 Request | 0,1% | Always Free |
| AmazonCloudWatch | TimedStorage-ByteHrs | 0,0004 | 0,0014 | 5,00 GB-Mo | 0,0% | Always Free |
| AmazonCloudWatch | CW:Requests | 20,00 | 68,89 | 1.000.000 Requests | 0,0% | Always Free |
| AWS Lambda | Lambda-GB-Second | 5,61 | 19,31 | 400.000 Lambda-GB-Second | 0,0% | Always Free |
| AWS Lambda | Request | 5,00 | 17,22 | 1.000.000 Request | 0,0% | Always Free |
| Amazon Simple Queue Service | Requests | 4,00 | 13,78 | 1.000.000 Requests | 0,0% | Always Free |
| Amazon Simple Notification Service | USE2-Requests-Tier1 | 3,00 | 10,33 | 1.000.000 Requests | 0,0% | Always Free |
| Amazon Simple Notification Service | Requests-Tier1 | 2,00 | 6,89 | 1.000.000 Requests | 0,0% | Always Free |
| AWS Glue | Catalog-Storage | 0,5000 | 1,72 | 1.000.000 Obj-Month | 0,0% | Always Free |

Fonte: [FP] `freetier get-free-tier-usage`, mês corrente.

## 8. Previsão

- **Gasto bruto no mês até ontem [CE]:** US$ 6,09.
- **Projeção linear para o fim do mês [CALC]:** US$ 18,77.
- **Previsão do Cost Explorer [CE]:** indisponível (DataUnavailableException: Insufficient amount of historical data.).

**Quando os créditos (US$ 153,27 [FP]) acabam** (o plano expira em 03/06/2027):

| Ritmo de gasto | US$/dia | Dias | Créditos acabam em | Antes da expiração? |
|---|---:|---:|---:|---|
| Média dos 5 últimos dias fechados [CE] | US$ 0,55 | 278 | 13/09/2027 | não |
| Último dia fechado (07/12) [CE] | US$ 0,76 | 201 | 27/06/2027 | não |
| Tudo ligado 24 h, preço de lista [INV + PL] | US$ 1,32 | 116 | 04/04/2027 | **sim** |

## 9. Anomalias e alertas

- Custo total de 07/12/2026: US$ 0,76, acima de 1,5x a média dos 4 dias anteriores (US$ 0,50).
- Direcionador 'Interface Endpoint (hora)' em 07/12/2026: US$ 0,15 contra média de US$ 0,00.
- Custo total de 08/12/2026: US$ 3,33, acima de 1,5x a média dos 5 dias anteriores (US$ 0,55) (dia parcial, o valor ainda pode subir).
- Direcionador 'S3 requisições Tier 1 (PUT, LIST)' em 08/12/2026: US$ 2,14 contra média de US$ 0,0001 (dia parcial, o valor ainda pode subir).
- Direcionador 'Interface Endpoint (hora)' em 08/12/2026: US$ 0,72 contra média de US$ 0,03 (dia parcial, o valor ainda pode subir).
- Serviço novo nos últimos 3 dias: AWS Cost Explorer (US$ 0,07).
- A projeção linear do mês (US$ 18,77) passa o orçamento 'Cost Budget DataRetail' (US$ 10,00).
- Créditos acabam em 04/04/2027 no ritmo 'Tudo ligado 24 h, preço de lista [INV + PL]' (US$ 1,32/dia), antes da expiração do plano (03/06/2027).

## 10. Comparação com o relatório anterior

Sem snapshot anterior em `docs/custos/dados/`.

## 11. Recomendações

| # | Ação | Economia estimada [PL] | Como |
|---:|---|---:|---|
| 1 | Alternativa maior: dispensar o Interface Endpoint `com.amazonaws.us-east-2.secretsmanager` | US$ 21,90/mês | Decisão de arquitetura, exige ADR: a Lambda de extração precisa ler o segredo por outro caminho. |
| 2 | Deixar o Interface Endpoint `com.amazonaws.us-east-2.secretsmanager` em 1 AZ (issue #46) | US$ 14,60/mês | O endpoint fica fora da stack SAM (ADR 0009): decidir no #46 e tirar as subnets extras com `aws ec2 modify-vpc-endpoint`. As Lambdas das outras AZs continuam alcançando o endpoint. |
| 3 | Pausar o RDS `database-erp-postgres-rds-pipeline` todo fim de dia (ADR 0010) | US$ 6,72/mês | Parado 14 h por dia: `aws rds stop-db-instance` à noite e `start-db-instance` antes de usar. Só a instância deixa de cobrar. |
| 4 | Retenção de 14 dias no log group `/aws/lambda/lambda_extract_bronze` | - | Declarar o log group no `template.yaml` (hoje a retenção é infinita). |

## Apêndice A: chamadas desta coleta

Cost Explorer (`us-east-1`, US$ 0,01 por requisição): 3 requisições = US$ 0,03.

- `diario_servico_tipo_uso`: `aws ce get-cost-and-usage --region us-east-1 --cli-input-json` com:

  ```json
  {"Filter": {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}, "Granularity": "DAILY", "GroupBy": [{"Key": "SERVICE", "Type": "DIMENSION"}, {"Key": "USAGE_TYPE", "Type": "DIMENSION"}], "Metrics": ["UnblendedCost"], "TimePeriod": {"End": "2026-12-09", "Start": "2026-12-01"}}
  ```

- `mensal_tipo_registro`: `aws ce get-cost-and-usage --region us-east-1 --cli-input-json` com:

  ```json
  {"Granularity": "MONTHLY", "GroupBy": [{"Key": "RECORD_TYPE", "Type": "DIMENSION"}], "Metrics": ["UnblendedCost"], "TimePeriod": {"End": "2026-12-09", "Start": "2026-12-01"}}
  ```

- `previsao_mes`: `aws ce get-cost-forecast --region us-east-1 --cli-input-json` com:

  ```json
  {"Filter": {"Not": {"Dimensions": {"Key": "RECORD_TYPE", "Values": ["Credit", "Refund"]}}}, "Granularity": "MONTHLY", "Metric": "UNBLENDED_COST", "TimePeriod": {"End": "2027-01-01", "Start": "2026-12-09"}}
  ```

Chamadas gratuitas (somente leitura), equivalentes na CLI:

```powershell
aws freetier get-account-plan-state --region us-east-1
aws freetier get-free-tier-usage --region us-east-1
aws budgets describe-budgets --account-id <conta> --region us-east-1
aws rds describe-db-instances --region us-east-2
aws rds describe-events --source-type db-instance --source-identifier database-erp-postgres-rds-pipeline --duration 10080 --region us-east-2
aws ec2 describe-addresses --region us-east-2
aws ec2 describe-vpc-endpoints --region us-east-2
aws ec2 describe-nat-gateways --region us-east-2
aws logs describe-log-groups --log-group-name-prefix /aws/lambda/ --region us-east-2
```

## Apêndice B: fontes indisponíveis

- `ce.previsao_mes`: DataUnavailableException: Insufficient amount of historical data.
