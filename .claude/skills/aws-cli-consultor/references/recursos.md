# Recursos do ambiente e comandos úteis

Região: `us-east-2`. `<conta>` é o account id (`aws sts get-caller-identity --query Account --output text`). `<stack>` é o nome do stack SAM. A fonte da verdade é o stack: `aws cloudformation describe-stack-resources --stack-name <stack>` e `sam list stack-outputs --stack-name <stack>`, definidos no `template.yaml`. Se este mapa divergir do stack, vale o stack.

## Mapa de recursos

| Recurso | Nome | Onde descobrir |
|---|---|---|
| Lambda Extractor (RDS → raw) | nome físico no stack | `describe-stack-resources` (tipo `AWS::Lambda::Function`) ou `sam list stack-outputs` |
| Bucket do data lake | `amnz-s3-datalake-ecommerce` (criado no console, fora do stack; pasta `raw/` é a zona de pouso) | fixo |
| RDS | `database-erp-postgres-rds-pipeline`, PostgreSQL 18 `db.t4g.micro`, público com allowlist de IP; schema `rds_erp_ecommerce` no banco `postgres` (criado no console, fora do stack) | fixo |
| Acesso à conta | Usuário `engenheiro-dados-igor`, grupo `data_aws_retail_rds`, policy `ecom-dp-free-plan-guardrail` | CLI, ADR 0006 (`docs/acesso-a-conta.md`) |

Bronze, Silver, Gold, Step Functions, Glue, Athena e SNS ainda não existem na stack. Não invente nomes para eles.

Logs: `/aws/lambda/<função>`. Descubra a função no stack, não adivinhe.

Pouso: `raw/rds_erp_ecommerce/<tabela>/ingestion_date=AAAA-MM-DD/<run_id>.parquet`. Watermarks: `raw/_control/watermarks/<tabela>.json`. O `raw/` é isolado na bucket policy: nem o usuário admin lê ou apaga, só o root e as funções autorizadas (ADR 0008).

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

# Invocar (Operação: lê o RDS e grava no raw/; o RDS precisa estar no ar)
aws lambda invoke --function-name $fn --cli-binary-format raw-in-base64-out --payload file://payload.json out.json
```
Mudar `Timeout`, `MemorySize` ou variáveis de ambiente pela CLI diverge do template: edite o `template.yaml` e rode `sam deploy`.

### S3 (data lake)
```powershell
$dl = "s3://amnz-s3-datalake-ecommerce"
aws s3 ls "$dl/" --human-readable
# raw/ (pouso e watermarks) só é legível pelas funções autorizadas e pelo root: AccessDenied aqui é o esperado.
```
Para analisar um Parquet baixado: `uv run python -c "import pandas as pd; print(pd.read_parquet('arquivo.parquet').head())"`.

Reextração completa: apagar `raw/_control/watermarks/` (só o root consegue, pela bucket policy). É destrutivo: peça confirmação.

### CloudWatch
```powershell
aws cloudwatch describe-alarms --state-value ALARM --output table
```
Só retorna alarmes que estejam definidos no `template.yaml`.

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
O RDS é público, mas só aceita os IPs `admin:<nome>` e o SG da Lambda. As regras de IP ficam fora do stack, de propósito. A carga é feita da máquina local com `scripts/apply_oltp.py` (e `--aws` para o `etl_reader`), e a extração roda pela Lambda na VPC padrão ([ADR 0007](../../../../docs/adr/0007-adocao-do-rds-e-do-s3-existentes.md)). Parado, o RDS religa sozinho depois de 7 dias.

### Custos
```powershell
$conta = aws sts get-caller-identity --query Account --output text
aws freetier get-account-plan-state --region us-east-1     # créditos restantes e expiração do Free plan
aws budgets describe-budgets --account-id $conta --query "Budgets[].{nome:BudgetName,limite:BudgetLimit.Amount,gasto:CalculatedSpend.ActualSpend.Amount}" --output table
# Cost Explorer: cada chamada custa USD 0,01
aws ce get-cost-and-usage --time-period Start=2026-12-01,End=2026-12-31 --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE
```
Para ver o que ainda está cobrando por hora: `aws rds describe-db-instances` e `aws ec2 describe-vpc-endpoints --query "VpcEndpoints[?VpcEndpointType=='Interface'].ServiceName"` (o projeto não usa Interface Endpoints; se aparecer algum, algo foi criado fora do stack).
