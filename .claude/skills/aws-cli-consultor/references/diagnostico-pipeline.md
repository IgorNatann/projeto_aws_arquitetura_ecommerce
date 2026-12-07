# Roteiro: o pipeline falhou

O fluxo é `Extrair → PromoverBronze → Silver → AvaliarDataQuality → Gold`. Cada tarefa tem retry, e as falhas vão para `NotificarFalha` ou `NotificarFalhaDQ` (SNS). O nome da execução é o `run_id`.

1. **Qual execução e onde parou**
   ```powershell
   $sm = terraform -chdir=infra/envs/dev output -raw state_machine_arn
   aws stepfunctions list-executions --state-machine-arn $sm --status-filter FAILED --max-items 3 --query "executions[].{nome:name,arn:executionArn,inicio:startDate}" --output table
   aws stepfunctions describe-execution --execution-arn <arn> --query "{status:status,erro:error,causa:cause}"
   aws stepfunctions get-execution-history --execution-arn <arn> --reverse-order --max-items 15 --query "events[?contains(type,'Failed') || contains(type,'Entered')].{tipo:type,etapa:stateEnteredEventDetails.name}" --output table
   ```
   O estado final `FalhaDataQuality` indica que os dados foram rejeitados pela Data Quality, não erro de código. Vá direto ao passo 3.

2. **Log da Lambda que falhou**, filtrando pelo `run_id`:
   ```powershell
   aws logs tail /aws/lambda/ecom-dp-dev-<extractor|bronze|silver|gold> --since 2h --filter-pattern '"<run_id>"'
   ```
   Causas típicas:
   - Extractor com timeout ou falha de conexão: o RDS está parado (`aws rds start-db-instance`), ainda não foi carregado (`scripts/apply_oltp.py`) ou o usuário `etl_reader` não existe (`scripts/apply_oltp.py --aws`, que é idempotente).
   - Falha em `PromoverBronze` com `ContractViolation`: um arquivo do `raw/` saiu do contrato (coluna nova ou tipo mudado na origem, linhas a menos, chave duplicada). A mensagem lista o problema por tabela. Nada foi promovido. Se a mudança na origem for legítima, atualize `src/pipeline/contracts/bronze.json` num PR e reexecute.
   - `AccessDenied` no S3: a role da função não tem acesso àquele prefixo, ou a bucket policy do `raw/` está negando. Corrija no Terraform, não na CLI.
   - `Task timed out`: veja `Timeout` e `MemorySize` com `get-function-configuration`. O ajuste também é feito no Terraform.

3. **Data Quality**: veja a quarentena e o relatório.
   ```powershell
   # Relatório (linhas lidas/quarentenadas e motivos por entidade)
   aws s3 cp "s3://amnz-s3-datalake-ecommerce/silver/_dq/reports/<run_id>.json" - | ConvertFrom-Json | ConvertTo-Json -Depth 6
   # Linhas rejeitadas: _quarantine/<entidade>/run_id=<run_id>/data.parquet (motivo na coluna _dq_motivo)
   aws s3 ls "s3://amnz-s3-datalake-ecommerce/silver/_quarantine/" --recursive | Select-String "run_id=<run_id>"
   ```
   As regras e o limite de quarentena (`dq_max_quarantine_ratio`) estão em `docs/data-quality.md`.

4. **Alarmes disparados**
   ```powershell
   aws cloudwatch describe-alarms --state-value ALARM --query "MetricAlarms[].{alarme:AlarmName,motivo:StateReason}" --output table
   ```

5. **Reexecutar**: depois de corrigir, rode `aws stepfunctions start-execution --state-machine-arn $sm`. A extração é incremental pelos watermarks. Reprocessar do zero significa apagar `raw/_control/watermarks/` (só o root, pela bucket policy), um passo destrutivo que exige confirmação.
