# Recursos do ambiente e comandos úteis

Região: `us-east-2`. `<conta>` é o account id (`aws sts get-caller-identity --query Account --output text`). `<stack>` é o nome do stack SAM. A fonte da verdade é o stack: `aws cloudformation describe-stack-resources --stack-name <stack>` e `sam list stack-outputs --stack-name <stack>`, definidos no `template.yaml`. Se este mapa divergir do stack, vale o stack.

## Mapa de recursos

| Recurso | Nome | Onde descobrir |
|---|---|---|
| Lambda de extração (RDS → `bronze/`, CSV) | `lambda_extract_bronze` (conferir no stack) | `describe-stack-resources` (tipo `AWS::Lambda::Function`) ou `sam list stack-outputs` |
| Bucket do data lake | `amnz-s3-datalake-ecommerce` (criado no console, fora do stack; a Lambda grava em `bronze/`) | fixo |
| RDS | `database-erp-postgres-rds-pipeline`, PostgreSQL 18 `db.t4g.micro`, público com allowlist de IP; schema `rds_erp_ecommerce` no banco `postgres` (criado no console, fora do stack) | fixo |
| Segredo do RDS | `prod/dataretail_rds/postgres` (Secrets Manager; chaves `username`, `password`, `host`, `port`; o banco vem de `DB_NAME`) | fixo; nunca imprimir o valor |
| Rede da Lambda | VPC padrão, 3 subnets, SG `default` (autorreferenciado, também no RDS e no Interface Endpoint do Secrets Manager) | `template.yaml` |
| Acesso à conta | Usuário `engenheiro-dados-igor`, grupo `data_aws_retail_rds`, policy `ecom-dp-free-plan-guardrail` | CLI, ADR 0006 (`docs/acesso-a-conta.md`) |

Bronze, Silver, Gold, Step Functions, Glue, Athena e SNS ainda não existem na stack. Não invente nomes para eles.

Logs: `/aws/lambda/<função>`. Descubra a função no stack, não adivinhe.

Saída: `bronze/<tabela>/<tabela>_AAAAMMDD_HHMMSS.csv`, uma extração completa (`SELECT *`) das 5 tabelas do schema `rds_erp_ecommerce` a cada invocação. Não há watermark nem `raw/`: a zona de pouso está suspensa ([ADR 0009](../../../../docs/adr/0009-sam-no-lugar-do-terraform.md)).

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

# Invocar (Operação: lê o RDS e grava CSV em bronze/; o RDS precisa estar no ar)
aws lambda invoke --function-name $fn --cli-binary-format raw-in-base64-out --payload file://payload.json out.json
```
Mudar `Timeout`, `MemorySize` ou variáveis de ambiente pela CLI diverge do template: edite o `template.yaml` e rode `sam deploy`.

### S3 (data lake)
```powershell
$dl = "s3://amnz-s3-datalake-ecommerce"
aws s3 ls "$dl/" --human-readable
aws s3 ls "$dl/bronze/" --recursive --human-readable
```
Para analisar um CSV baixado: `uv run python -c "import pandas as pd; print(pd.read_csv('arquivo.csv').head())"`.

Cada invocação gera novos arquivos com timestamp (não sobrescreve). Apagar `bronze/` com `s3 rm --recursive` é destrutivo: liste antes e peça confirmação.

### CloudWatch
```powershell
aws cloudwatch describe-alarms --state-value ALARM --output table
```
Só retorna alarmes que estejam definidos no `template.yaml`.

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
Para ver o que ainda está cobrando por hora: `aws rds describe-db-instances` e `aws ec2 describe-vpc-endpoints --query "VpcEndpoints[?VpcEndpointType=='Interface'].ServiceName"` (esperado: o do Secrets Manager, que a Lambda usa e cobra por hora e por AZ; fora o S3, que é Gateway e gratuito, qualquer outro foi criado fora do projeto).
