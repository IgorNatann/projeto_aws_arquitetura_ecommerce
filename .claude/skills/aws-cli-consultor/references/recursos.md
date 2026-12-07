# Recursos do ambiente dev e comandos úteis

Prefixo: `ecom-dp-dev` (`var.project` + `var.environment`). Região: `us-east-2`. `<conta>` é o account id (`aws sts get-caller-identity --query Account --output text`). A fonte da verdade é `terraform -chdir=infra/envs/dev output`. Se este mapa divergir dos `.tf`, valem os `.tf`.

## Mapa de recursos

| Recurso | Nome | Output do Terraform |
|---|---|---|
| Lambda de carga do OLTP | `ecom-dp-dev-oltp-loader` | `oltp_loader_function` |
| Lambda Extractor (RDS → Bronze) | `ecom-dp-dev-extractor` | `extractor_function` |
| Lambda Silver | `ecom-dp-dev-silver` | `silver_function` |
| Lambda Gold | `ecom-dp-dev-gold` | `gold_function` |
| Step Functions | `ecom-dp-dev-pipeline` | `state_machine_arn` |
| Buckets | `ecom-dp-dev-{bronze,silver,gold,athena-results}-<conta>` | `data_lake_buckets` |
| Glue databases | `ecom_dp_dev_silver`, `ecom_dp_dev_gold` | `glue_databases` |
| Workgroup Athena | `ecom-dp-dev` (corta consultas acima de 100 MB) | `athena_workgroup` |
| Tópico SNS | `ecom-dp-dev-alerts` | `alerts_topic_arn` |
| Dashboard | `ecom-dp-dev` | `dashboard_url` |
| Budget | `ecom-dp-dev-mensal` (padrão USD 10) | — |
| RDS | PostgreSQL 16 `db.t4g.micro`, privado | `rds_address` |
| Bucket do state | `ecom-dp-tfstate-<conta>-us-east-2` (não mexer) | output do `infra/bootstrap` |
| Roles do CI | `ecom-dp-github-plan`, `ecom-dp-github-deploy` | output do `infra/bootstrap` |

Logs: `/aws/lambda/ecom-dp-dev-<função>` e `/aws/vendedlogs/states/ecom-dp-dev-pipeline`, com retenção de 14 dias. Métricas próprias: namespace `EcomDataPlatform` (ex.: `DQFailed`).

Layout do Bronze: `rds_erp_ecommerce/<tabela>/ingestion_date=AAAA-MM-DD/<run_id>.parquet`. Watermarks: `_control/watermarks/<tabela>.json`. Na Silver: quarentena em `_quarantine/<entidade>/run_id=<run_id>/data.parquet` (expira em 90 dias) e relatório de Data Quality em `_dq/reports/<run_id>.json`.

## Comandos por serviço

### Identidade e ambiente
```powershell
aws sts get-caller-identity
terraform -chdir=infra/envs/dev output
```

### Lambda
```powershell
# Carga inicial do OLTP no RDS (Operação; RDS precisa existir)
aws lambda invoke --function-name ecom-dp-dev-oltp-loader out.json; Get-Content out.json

# Configuração atual (Leitura)
aws lambda get-function-configuration --function-name ecom-dp-dev-silver --query "{runtime:Runtime,mem:MemorySize,timeout:Timeout,arch:Architectures}" --output table

# Logs recentes (Leitura)
aws logs tail /aws/lambda/ecom-dp-dev-extractor --since 1h
aws logs tail /aws/lambda/ecom-dp-dev-silver --since 30m --follow
aws logs tail /aws/lambda/ecom-dp-dev-gold --since 2h --filter-pattern ERROR
```

### Step Functions
```powershell
$sm = terraform -chdir=infra/envs/dev output -raw state_machine_arn

aws stepfunctions start-execution --state-machine-arn $sm      # Operação
aws stepfunctions list-executions --state-machine-arn $sm --max-items 5 --query "executions[].{nome:name,status:status,inicio:startDate}" --output table
aws stepfunctions describe-execution --execution-arn <arn> --query "{status:status,erro:error,causa:cause}"
aws stepfunctions get-execution-history --execution-arn <arn> --reverse-order --max-items 10 --query "events[].{tipo:type,id:id}" --output table
```

### S3 (data lake)
```powershell
$conta = aws sts get-caller-identity --query Account --output text
aws s3 ls "s3://ecom-dp-dev-bronze-$conta/rds_erp_ecommerce/" --recursive --human-readable --summarize
aws s3 ls "s3://ecom-dp-dev-silver-$conta/_quarantine/" --recursive
aws s3 cp "s3://ecom-dp-dev-bronze-$conta/_control/watermarks/" .\tmp\watermarks\ --recursive   # baixar: Operação
```
Para analisar um Parquet baixado: `uv run python -c "import pandas as pd; print(pd.read_parquet('arquivo.parquet').head())"`.

Destrutivo: `aws s3 rm "s3://ecom-dp-dev-bronze-$conta/_control/watermarks/" --recursive` força a reextração completa. Rode antes com `--dryrun` e peça confirmação.

### Athena
Prefira as *saved queries* e as views (`uv run python scripts/athena_views.py`). Pela CLI:
```powershell
$q = aws athena start-query-execution --work-group ecom-dp-dev --query-execution-context Database=ecom_dp_dev_gold --query-string "SELECT * FROM vw_vendas_mensais LIMIT 10" --query QueryExecutionId --output text
aws athena get-query-execution --query-execution-id $q --query "QueryExecution.{estado:Status.State,motivo:Status.StateChangeReason,bytes:Statistics.DataScannedInBytes}"
aws athena get-query-results --query-execution-id $q --output table
aws athena list-named-queries --work-group ecom-dp-dev
```
Custo: por TB lido, com mínimo de 10 MB por consulta (frações de centavo no volume atual).

### Glue
```powershell
aws glue get-tables --database-name ecom_dp_dev_gold --query "TableList[].Name" --output table
aws glue get-table --database-name ecom_dp_dev_silver --name <tabela> --query "Table.StorageDescriptor.Columns"
```

### CloudWatch e SNS
```powershell
aws cloudwatch describe-alarms --alarm-name-prefix ecom-dp-dev --query "MetricAlarms[].{alarme:AlarmName,estado:StateValue}" --output table
aws cloudwatch describe-alarms --state-value ALARM --output table
aws sns list-subscriptions-by-topic --topic-arn (terraform -chdir=infra/envs/dev output -raw alerts_topic_arn)
```
Assinatura com status `PendingConfirmation` significa que o link do e-mail de confirmação ainda não foi clicado.

### RDS
```powershell
aws rds describe-db-instances --query "DBInstances[].{id:DBInstanceIdentifier,status:DBInstanceStatus,classe:DBInstanceClass}" --output table
```
O RDS é privado, sem acesso da máquina local. A carga e a extração rodam por Lambda dentro da VPC ([ADR 0004](../../../../docs/adr/0004-rede-e-credenciais-do-rds.md)).

### Custos
```powershell
aws budgets describe-budgets --account-id $conta --query "Budgets[].{nome:BudgetName,limite:BudgetLimit.Amount,gasto:CalculatedSpend.ActualSpend.Amount}" --output table
# Cost Explorer: cada chamada custa USD 0,01
aws ce get-cost-and-usage --time-period Start=2026-12-01,End=2026-12-31 --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE
```
Para ver o que ainda está cobrando por hora: `aws rds describe-db-instances` e `aws ec2 describe-vpc-endpoints --query "VpcEndpoints[?VpcEndpointType=='Interface'].ServiceName"`.
