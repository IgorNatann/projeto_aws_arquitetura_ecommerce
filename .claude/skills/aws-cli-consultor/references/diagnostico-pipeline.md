# Roteiro: a extração falhou

Hoje a stack tem só a Lambda de extração (RDS → `bronze/`, CSV). Bronze, Silver, Gold, Step Functions, Data Quality e alertas por SNS ainda não existem na stack. Descubra o nome da função em [recursos.md](recursos.md).

1. **Log da Lambda**, filtrando pelo `run_id` quando houver:
   ```powershell
   $fn = aws cloudformation describe-stack-resources --stack-name <stack> --query "StackResources[?ResourceType=='AWS::Lambda::Function'].PhysicalResourceId" --output text
   aws logs tail "/aws/lambda/$fn" --since 2h --filter-pattern ERROR
   aws lambda get-function-configuration --function-name $fn --query "{runtime:Runtime,mem:MemorySize,timeout:Timeout,estado:LastUpdateStatus}" --output table
   ```
   Causas típicas:
   - Timeout ou falha de conexão com o RDS: o RDS está parado (`aws rds start-db-instance`), ainda não foi carregado (`scripts/apply_oltp.py`), o SG da função não alcança o RDS ou o Secrets Manager (a Lambda precisa do SG `default` e das subnets da VPC do RDS), ou o segredo `prod/dataretail_rds/postgres` mudou. Não imprima o valor do segredo.
   - `AccessDenied` no S3: a role da função só grava em `bronze/*` (`s3:PutObject`); outro prefixo é negado. Corrija no `template.yaml` e rode `sam deploy`, não na CLI.
   - `Task timed out`: veja `Timeout` e `MemorySize` no comando acima. O ajuste também é feito no `template.yaml`.

2. **Falha no deploy**: veja os eventos do stack.
   ```powershell
   aws cloudformation describe-stack-events --stack-name <stack> --max-items 15 --query "StackEvents[?contains(ResourceStatus,'FAILED')].{recurso:LogicalResourceId,motivo:ResourceStatusReason}" --output table
   ```

3. **Alarmes disparados** (só se existirem no `template.yaml`)
   ```powershell
   aws cloudwatch describe-alarms --state-value ALARM --query "MetricAlarms[].{alarme:AlarmName,motivo:StateReason}" --output table
   ```

4. **Reexecutar**: depois de corrigir no `template.yaml` e publicar com `sam deploy`, invoque a Lambda de novo. A extração é completa a cada execução e grava arquivos novos com timestamp, sem sobrescrever os anteriores.
