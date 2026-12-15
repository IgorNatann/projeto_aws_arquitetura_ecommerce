# Roteiro: uma Lambda do pipeline falhou

A stack `ecom-dp-extract` tem três Lambdas: a extração (`lambda_extract_bronze`, RDS → `bronze/`, CSV), a Silver (`lambda_silver`, `bronze/` → `silver/`, Parquet) e a Gold (`lambda_gold`, `silver/` → `gold/`, star schema). Fora da stack, criados pela CLI ou no console e versionados em `infra/`: as máquinas do Step Functions, o agendamento das 00h, o e-mail de falha (EventBridge → SNS `ecom-dp-alertas`) e 7 alarmes do CloudWatch ([ADR 0015](../../../../docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)). Nomes e ARNs em [recursos.md](recursos.md).

0. **Qual execução falhou:** o e-mail de falha traz a máquina e a execução. Pela CLI:
   ```powershell
   aws stepfunctions list-executions --state-machine-arn <arn da step-datalake-ingestion> --status-filter FAILED --max-items 5 --query "executions[].{nome:name,inicio:startDate}" --output table
   aws stepfunctions get-execution-history --execution-arn <arn da execução> --reverse-order --max-items 5 --query "events[?contains(type,'Failed')].{tipo:type,detalhe:taskFailedEventDetails.cause || lambdaFunctionFailedEventDetails.cause}"
   ```
   O passo que falhou aponta a Lambda; siga no item 1 ou 2. Falha na extração logo depois de religar o RDS é esperada: ele leva alguns minutos para ficar `available`.

1. **Log da extração:**
   ```powershell
   $fn = "lambda_extract_bronze"
   aws logs tail "/aws/lambda/$fn" --since 2h --filter-pattern ERROR
   aws lambda get-function-configuration --function-name $fn --query "{runtime:Runtime,mem:MemorySize,timeout:Timeout,estado:LastUpdateStatus}" --output table
   ```
   Causas típicas:
   - Timeout ou falha de conexão com o RDS: o RDS está parado (`aws rds start-db-instance`), ainda não foi carregado (`scripts/apply_oltp.py`), ou o SG da função não alcança o RDS (a Lambda precisa do SG `default` e das subnets da VPC do RDS). A extração não usa o Secrets Manager desde 10/12/2026.
   - Com a autenticação IAM ([ADR 0014](../../../../docs/adr/0014-autenticacao-iam-do-rds-na-extracao.md)): `PAM authentication failed for user "etl_reader"` indica autenticação IAM desligada no RDS, usuário sem `rds_iam` ou `DbiResourceId` errado no template (`aws rds describe-db-instances --query "DBInstances[0].[IAMDatabaseAuthenticationEnabled,DbiResourceId]"`); erro de certificado indica `global-bundle.pem` ausente no pacote.
   - `AccessDenied` no S3: a role da função só grava em `bronze/*` (`s3:PutObject`); outro prefixo é negado. Corrija no `template.yaml` e rode `sam deploy`, não na CLI.
   - `Task timed out`: veja `Timeout` e `MemorySize` no comando acima. O ajuste também é feito no `template.yaml`.

2. **Log da Silver ou da Gold:** os mesmos comandos, com `$fn = "lambda_silver"` ou `"lambda_gold"`. Causas típicas:
   - `AccessDenied` no S3: a role da Silver só lê `bronze/*` e lê, grava e apaga em `silver/*`; a da Gold só lê `silver/*` e grava e apaga em `gold/*`. As duas listam só os próprios prefixos.
   - Gold com evento inválido: ela espera `{"table": "<tabela>"}`, uma tabela por invocação, com o nome de uma das 7 tabelas do `catalog.py`; outro valor gera `ValueError`.
   - Nenhuma linha nova (`files_read` vazio): não é falha. A Silver é incremental e só lê os CSVs depois do watermark (`silver/_control/watermarks/<tabela>.json`). Para reconstruir tudo, invoque com `{"full_refresh": true}`.
   - Falha ao gravar o log de qualidade: não bloqueia a Silver. O erro aparece no log, e as métricas EMF (namespace `EcomDataPlatform`) continuam publicadas.

3. **Falha no deploy**: veja os eventos do stack.
   ```powershell
   aws cloudformation describe-stack-events --stack-name <stack> --max-items 15 --query "StackEvents[?contains(ResourceStatus,'FAILED')].{recurso:LogicalResourceId,motivo:ResourceStatusReason}" --output table
   ```

4. **Alarmes disparados** (os 7 de [`infra/cloudwatch/alarmes.json`](../../../../infra/cloudwatch/alarmes.json); `uv run python scripts/cloudwatch_alarmes.py --check` compara com o publicado)
   ```powershell
   aws cloudwatch describe-alarms --state-value ALARM --query "MetricAlarms[].{alarme:AlarmName,motivo:StateReason}" --output table
   ```

5. **Reexecutar**: depois de corrigir no `template.yaml` e publicar com `sam deploy`, invoque a Lambda de novo. A extração é completa a cada execução e grava arquivos novos com timestamp, sem sobrescrever os anteriores. A Silver é idempotente: reprocessar não duplica chaves.
