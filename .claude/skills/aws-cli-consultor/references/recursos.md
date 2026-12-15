# Recursos do ambiente e comandos úteis

Região: `us-east-2`. `<conta>` é o account id (`aws sts get-caller-identity --query Account --output text`). `<stack>` é o nome do stack SAM. A fonte da verdade é o stack: `aws cloudformation describe-stack-resources --stack-name <stack>` e `sam list stack-outputs --stack-name <stack>`, definidos no `template.yaml`. Se este mapa divergir do stack, vale o stack.

## Mapa de recursos

| Recurso | Nome | Onde descobrir |
|---|---|---|
| Lambda de extração (RDS → `bronze/`, CSV) | `lambda_extract_bronze` (conferir no stack) | `describe-stack-resources` (tipo `AWS::Lambda::Function`) ou `sam list stack-outputs` |
| Lambda Silver (`bronze/` → `silver/`, Parquet) | `lambda_silver`, fora da VPC, log group `/aws/lambda/lambda_silver` (14 dias) | output `LambdaSilverName` |
| Lambda Gold (`silver/` → `gold/`, star schema) | `lambda_gold`, fora da VPC, uma tabela por evento `{"table": "<tabela>"}`, log group `/aws/lambda/lambda_gold` (14 dias) | output `LambdaGoldName` |
| Catálogo do Athena | databases `bronze` (5 tabelas), `silver` (6, pelas DDLs de `sql/athena/silver/`) e `gold` (7 tabelas e 2 views, de `sql/athena/gold/` e `sql/athena/views/`); workgroup `primary`; resultados em `s3://amnz-s3-datalake-ecommerce/athena-results/` | `aws glue get-tables --database-name silver` |
| Bucket do data lake | `amnz-s3-datalake-ecommerce` (criado no console, fora do stack; a Lambda grava em `bronze/`) | fixo |
| RDS | `database-erp-postgres-rds-pipeline`, PostgreSQL 18 `db.t4g.micro`, público com allowlist de IP; schema `rds_erp_ecommerce` no banco `postgres` (criado no console, fora do stack) | fixo |
| Segredo do RDS | `prod/dataretail_rds/postgres` (Secrets Manager; chaves `username`, `password`, `host`, `port`). Só para administração: desde 10/12/2026 a extração entra como `etl_reader` com token IAM ([ADR 0014](../../../../docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)) | fixo; nunca imprimir o valor |
| Rede da Lambda | VPC padrão, 3 subnets, SG `default` (autorreferenciado, também no RDS). Sem Interface Endpoint desde 10/12/2026 (ADR 0014); o S3 vai pelo Gateway Endpoint | `template.yaml` |
| Acesso à conta | Usuário `engenheiro-dados-igor` (dia a dia, `aws login`), grupo `data_aws_retail_rds`, policy `ecom-dp-free-plan-guardrail`. O root da conta e o usuário mestre `root` do RDS são só para administração | CLI, ADR 0006 ([`docs/acesso-a-conta.md`](../../../../docs/acesso-a-conta.md#identidades-em-uso)) |
| Deploy | Role de serviço `ecom-dp-cfn-deploy` (fora do stack), via `scripts/sam_deploy.py` | ADR 0013 |

A stack tem as três Lambdas (extração, Silver e Gold), as roles e os log groups da Silver e da Gold. Orquestração e observabilidade existem desde 14/12/2026, **fora da stack**, criadas pela CLI ou no console a partir dos arquivos de `infra/` (levá-las para o SAM segue na [#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11) e na [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13)):

| Recurso | Nome | Fonte no repositório |
|---|---|---|
| Máquinas do Step Functions | `step-datalake-ingestion` (extração → Silver → Gold) e `step-datalake-sales-gold` (Map com as 7 tabelas da Gold) | [`infra/stepfunctions/`](../../../../infra/stepfunctions/README.md) |
| Agendamento | `ecom-dp-ingestao-diaria` (EventBridge Scheduler, 00h) | [`infra/scheduler/`](../../../../infra/scheduler/README.md) |
| Alerta de falha | Regra do EventBridge `ecom-dp-pipeline-falha` → tópico SNS `ecom-dp-alertas` (e-mail) | [`infra/alertas/`](../../../../infra/alertas/README.md) |
| Alarmes do CloudWatch | 7 alarmes `ecom-dp-*` (erros, throttles, perto do timeout, invocação perdida do Scheduler, itens removidos na Silver), no mesmo tópico | [`infra/cloudwatch/alarmes.json`](../../../../infra/cloudwatch/alarmes.json) |
| Dashboard | `ecom-dp-pipeline` | [`infra/cloudwatch/`](../../../../infra/cloudwatch/README.md) |

Não invente outros nomes: confira nesses arquivos.

Logs: `/aws/lambda/<função>`. Descubra a função no stack, não adivinhe.

Saída da extração: `bronze/<tabela>/<tabela>_AAAAMMDD_HHMMSS.csv`, uma extração completa (`SELECT *`) das 5 tabelas do schema `rds_erp_ecommerce` a cada invocação. Não há watermark nem `raw/`: a zona de pouso está suspensa ([ADR 0009](../../../../docs/adr/0009-sam-no-lugar-do-terraform.md)).

## Comandos por serviço

### Identidade e ambiente
```powershell
aws sts get-caller-identity
aws cloudformation describe-stacks --stack-name <stack> --query "Stacks[0].{estado:StackStatus,outputs:Outputs}"
aws cloudformation describe-stack-resources --stack-name <stack> --query "StackResources[].{logico:LogicalResourceId,tipo:ResourceType,fisico:PhysicalResourceId}" --output table
sam list stack-outputs --stack-name <stack>
```

### Lambda
```powershell
$fn = aws cloudformation describe-stack-resources --stack-name <stack> --query "StackResources[?ResourceType=='AWS::Lambda::Function'].PhysicalResourceId" --output text

# Configuração atual (Leitura)
aws lambda get-function-configuration --function-name $fn --query "{runtime:Runtime,mem:MemorySize,timeout:Timeout,arch:Architectures}" --output table

# Logs recentes (Leitura)
aws logs tail "/aws/lambda/$fn" --since 1h
aws logs tail "/aws/lambda/$fn" --since 30m --follow
aws logs tail "/aws/lambda/$fn" --since 2h --filter-pattern ERROR

# Invocar a extração (Operação: lê o RDS e grava CSV em bronze/; o RDS precisa estar no ar)
aws lambda invoke --function-name lambda_extract_bronze --cli-binary-format raw-in-base64-out --payload file://payload.json out.json

# Invocar a Silver (Operação: lê os CSVs novos do bronze/ e grava Parquet em silver/; não precisa do RDS)
# payload.json: {} (incremental) ou {"full_refresh": true} (reconstrói a partir do Bronze)
aws lambda invoke --function-name lambda_silver --cli-binary-format raw-in-base64-out --payload file://payload.json out.json

# Invocar a Gold (Operação: monta uma tabela do star schema a partir da Silver)
# payload.json: {"table": "dim_date"}, uma tabela por invocação (cada uma lê só a Silver)
aws lambda invoke --function-name lambda_gold --cli-binary-format raw-in-base64-out --payload file://payload.json out.json
```
Com três Lambdas na stack, a consulta de `$fn` acima devolve as três: use o nome direto (`lambda_extract_bronze`, `lambda_silver` ou `lambda_gold`).
Mudar `Timeout`, `MemorySize` ou variáveis de ambiente pela CLI diverge do template: edite o `template.yaml` e rode `sam deploy`.

### S3 (data lake)
```powershell
$dl = "s3://amnz-s3-datalake-ecommerce"
aws s3 ls "$dl/" --human-readable
aws s3 ls "$dl/bronze/" --recursive --human-readable
```
A Silver grava em `silver/<tabela>/` (com `year=/month=` em `pedidos` e `pagamentos`), o watermark de cada tabela em `silver/_control/watermarks/` e o log de qualidade em `silver/data_quality_log/`. Apagar um watermark faz a próxima execução reler o Bronze.
Para analisar um CSV baixado: `uv run python -c "import pandas as pd; print(pd.read_csv('arquivo.csv').head())"`.

Cada invocação gera novos arquivos com timestamp (não sobrescreve). Apagar `bronze/` com `s3 rm --recursive` é destrutivo: liste antes e peça confirmação.

### Athena
```powershell
# Leitura (cobra US$ 5 por TB lido, mínimo de 10 MB por consulta). O workgroup primary não tem local de resultados: passe-o sempre pela CLI.
$id = aws athena start-query-execution --query-string "SELECT count(*) FROM silver.pedidos" --work-group primary --result-configuration OutputLocation=s3://amnz-s3-datalake-ecommerce/athena-results/ --query QueryExecutionId --output text
aws athena get-query-execution --query-execution-id $id --query "QueryExecution.Status.State" --output text
aws athena get-query-results --query-execution-id $id --query "ResultSet.Rows[1:].Data[].VarCharValue" --output text
```
Roteiro completo de teste do pipeline com dados novos: [`docs/teste-ponta-a-ponta.md`](../../../../docs/teste-ponta-a-ponta.md).

### CloudWatch
```powershell
aws cloudwatch describe-alarms --state-value ALARM --output table
```
Os alarmes não estão no `template.yaml`: são os 7 de [`infra/cloudwatch/alarmes.json`](../../../../infra/cloudwatch/alarmes.json), aplicados por `scripts/cloudwatch_alarmes.py` ([ADR 0015](../../../../docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)).

### RDS
```powershell
aws rds describe-db-instances --query "DBInstances[].{id:DBInstanceIdentifier,status:DBInstanceStatus,classe:DBInstanceClass}" --output table
# Conferir as proteções da ADR 0010 (esperado: disco 20, max vazio = sem autoescala, protecao True)
aws rds describe-db-instances --db-instance-identifier database-erp-postgres-rds-pipeline --query "DBInstances[0].{disco:AllocatedStorage,max:MaxAllocatedStorage,protecao:DeletionProtection}" --output table
```
O RDS fica fora da stack: a configuração dele muda só pela CLI e com ADR ([ADR 0010](../../../../docs/adr/0010-protecoes-e-pausa-do-rds.md)). Nunca sugira `--no-deletion-protection` nem `--max-allocated-storage` acima de 20 sem uma decisão explícita.
```powershell
uv run python scripts/rds_acesso_ip.py --listar             # Leitura: IPs liberados (admin:<nome>)
uv run python scripts/rds_acesso_ip.py --nome trabalho      # Operação: libera o IP público atual
aws rds stop-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline    # Operação: pausa diária (ADR 0010)
aws rds start-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline
```
O RDS é público, mas só aceita os IPs `admin:<nome>` e o SG da Lambda. As regras de IP ficam fora do stack, de propósito. A carga é feita da máquina local com `scripts/apply_oltp.py`, e a extração roda pela Lambda na VPC padrão ([ADR 0009](../../../../docs/adr/0009-sam-no-lugar-do-terraform.md)). Parado, o RDS religa sozinho depois de 7 dias.

### Custos
```powershell
$conta = aws sts get-caller-identity --query Account --output text
aws freetier get-account-plan-state --region us-east-1     # créditos restantes e expiração do Free plan
aws budgets describe-budgets --account-id $conta --query "Budgets[].{nome:BudgetName,limite:BudgetLimit.Amount,gasto:CalculatedSpend.ActualSpend.Amount}" --output table
# Cost Explorer: cada chamada custa USD 0,01
aws ce get-cost-and-usage --time-period Start=2026-12-01,End=2026-12-31 --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE
```
Para ver o que ainda está cobrando por hora: `aws rds describe-db-instances` e `aws ec2 describe-vpc-endpoints --query "VpcEndpoints[?VpcEndpointType=='Interface'].ServiceName"` (esperado: nenhum. O do Secrets Manager foi apagado em 10/12/2026, com a autenticação IAM; o do S3 é Gateway e gratuito. Qualquer Interface Endpoint que aparecer foi criado fora do projeto e cobra por hora e por AZ).
