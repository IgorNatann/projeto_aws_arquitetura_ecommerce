# Recursos do ambiente dev e comandos úteis

Prefixo: `ecom-dp-dev` (`var.project` + `var.environment`). Região: `us-east-2`. `<conta>` é o account id (`aws sts get-caller-identity --query Account --output text`). A fonte da verdade é `terraform -chdir=infra/envs/dev output`. Se este mapa divergir dos `.tf`, valem os `.tf`.

## Mapa de recursos

| Recurso | Nome | Output do Terraform |
|---|---|---|
| Lambda Extractor (RDS → raw) | `ecom-dp-dev-extractor` | `extractor_function` |
| Lambda Bronze (raw → Bronze, contrato) | `ecom-dp-dev-bronze` | `bronze_function` |
| Lambda Silver | `ecom-dp-dev-silver` | `silver_function` |
| Lambda Gold | `ecom-dp-dev-gold` | `gold_function` |
| Step Functions | `ecom-dp-dev-pipeline` | `state_machine_arn` |
| Bucket do data lake | `amnz-s3-datalake-ecommerce` (pastas `raw/`, `bronze/`, `silver/`, `gold/`, `athena-results/`) | `data_lake_bucket`, `data_lake_layers` |
| Glue databases | `ecom_dp_dev_silver`, `ecom_dp_dev_gold` | `glue_databases` |
| Workgroup Athena | `ecom-dp-dev` (corta consultas acima de 100 MB) | `athena_workgroup` |
| Tópico SNS | `ecom-dp-dev-alerts` | `alerts_topic_arn` |
| Dashboard | `ecom-dp-dev` | `dashboard_url` |
| Budget | `ecom-dp-dev-mensal` (padrão USD 10) | — |
| RDS | `database-erp-postgres-rds-pipeline`, PostgreSQL 18 `db.t4g.micro`, público com allowlist de IP; schema `rds_erp_ecommerce` no banco `postgres` | `rds_address`, `rds_security_group_id` |
| Acesso à conta | Usuário `engenheiro-dados-igor`, grupo `data_aws_retail_rds`, policy `ecom-dp-free-plan-guardrail` | — (CLI, ADR 0006) |
| Bucket do state | `ecom-dp-tfstate-<conta>-us-east-2` (não mexer) | output do `infra/bootstrap` |
| Roles do CI | `ecom-dp-github-plan`, `ecom-dp-github-deploy` | output do `infra/bootstrap` |

Logs: `/aws/lambda/ecom-dp-dev-<função>` e `/aws/vendedlogs/states/ecom-dp-dev-pipeline`, com retenção de 14 dias. Métricas próprias: namespace `EcomDataPlatform` (ex.: `DQFailed`).

Tudo no bucket `amnz-s3-datalake-ecommerce`, uma pasta por camada. Pouso: `raw/rds_erp_ecommerce/<tabela>/ingestion_date=AAAA-MM-DD/<run_id>.parquet` (mesma chave no `bronze/` depois de validado). Watermarks: `raw/_control/watermarks/<tabela>.json`. O `raw/` é isolado na bucket policy: nem o usuário admin lê ou apaga, só o root (ADR 0008). Silver: quarentena em `silver/_quarantine/<entidade>/run_id=<run_id>/data.parquet` (expira em 90 dias) e relatório de Data Quality em `silver/_dq/reports/<run_id>.json`.

## Comandos por serviço

### Identidade e ambiente
```powershell
aws sts get-caller-identity
terraform -chdir=infra/envs/dev output
```

### Lambda
```powershell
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
$dl = "s3://amnz-s3-datalake-ecommerce"
aws s3 ls "$dl/bronze/rds_erp_ecommerce/" --recursive --human-readable --summarize
aws s3 ls "$dl/silver/_quarantine/" --recursive
# raw/ (pouso e watermarks) só é legível pelas Lambdas e pelo root: AccessDenied aqui é o esperado.
```
Para analisar um Parquet baixado: `uv run python -c "import pandas as pd; print(pd.read_parquet('arquivo.parquet').head())"`.

Reextração completa: apagar `raw/_control/watermarks/` (só o root consegue, pela bucket policy). É destrutivo: peça confirmação.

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
```powershell
uv run python scripts/rds_acesso_ip.py --listar             # Leitura: IPs liberados (admin:<nome>)
uv run python scripts/rds_acesso_ip.py --nome trabalho      # Operação: libera o IP público atual
aws rds stop-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline    # Operação: poupa créditos
aws rds start-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline
```
O RDS é público, mas só aceita os IPs `admin:<nome>` e o SG das Lambdas. As regras de IP ficam fora do Terraform, de propósito. A carga é feita da máquina local com `scripts/apply_oltp.py` (e `--aws` para o `etl_reader`), e a extração roda pela Lambda na VPC padrão ([ADR 0007](../../../../docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)). Parado, o RDS religa sozinho depois de 7 dias.

### Custos
```powershell
$conta = aws sts get-caller-identity --query Account --output text
aws freetier get-account-plan-state --region us-east-1     # créditos restantes e expiração do Free plan
aws budgets describe-budgets --account-id $conta --query "Budgets[].{nome:BudgetName,limite:BudgetLimit.Amount,gasto:CalculatedSpend.ActualSpend.Amount}" --output table
# Cost Explorer: cada chamada custa USD 0,01
aws ce get-cost-and-usage --time-period Start=2026-12-01,End=2026-12-31 --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE
```
Para ver o que ainda está cobrando por hora: `aws rds describe-db-instances` e `aws ec2 describe-vpc-endpoints --query "VpcEndpoints[?VpcEndpointType=='Interface'].ServiceName"` (o projeto não usa Interface Endpoints; se aparecer algum, algo foi criado fora do Terraform).
