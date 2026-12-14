# Step Functions

Orquestração do pipeline Bronze → Silver → Gold. As duas máquinas de estado foram **criadas no console**, como no curso, e ficam **fora da stack SAM**. Esta pasta guarda uma cópia exportada do que está publicado, para versionar, revisar em PR e conseguir recriar. Levá-las para o `template.yaml` continua planejado na [#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11).

| Arquivo | Conteúdo |
|---|---|
| `<máquina>.asl.json` | A definição, em Amazon States Language (JSONata) |
| `<máquina>.config.json` | Tipo, role, log, tracing e as policies da role |

## As máquinas

**`step-datalake-ingestion`** (Standard), o fluxo principal:

| Passo | Recurso | O que faz |
|---|---|---|
| `lambda_bronze` | `lambda:invoke` | Extrai o RDS para `bronze/` (`lambda_extract_bronze`). Uma falha para o fluxo |
| `lambda_silver_teste` | `lambda:invoke` | Transforma o Bronze novo em `silver/` (`lambda_silver`) |
| `Step Functions StartExecution Gold` | `states:startExecution.sync:2` | Dispara a `step-datalake-sales-gold` e espera ela terminar |

**`step-datalake-sales-gold`** (Standard): um Map inline que invoca a `lambda_gold` uma vez por tabela, com o evento `{"table": ...}`. As 7 tabelas rodam em paralelo, o que funciona porque nenhuma tabela da Gold lê outra da Gold, só a Silver. A conta permite 10 Lambdas simultâneas; o retry em `Lambda.TooManyRequestsException` cobre um eventual throttling.

Todo passo `lambda:invoke` tem retry de 3 tentativas para os erros transitórios do serviço Lambda.

## Permissões

As roles são as que o console gera (`service-role/StepFunctions-<máquina>-role-*`), com policies escopadas:

| Role | Pode |
|---|---|
| Ingestão | `lambda:InvokeFunction` na `lambda_extract_bronze` e na `lambda_silver`; `states:StartExecution` na máquina da Gold; `states:DescribeExecution` e `StopExecution`; `events:PutRule`, `PutTargets` e `DescribeRule` na regra gerenciada `StepFunctionsGetEventsForStepFunctionsExecutionRule`, que o `.sync` usa para saber quando a Gold terminou; X-Ray |
| Gold | `lambda:InvokeFunction` na `lambda_gold`; X-Ray |

Ao salvar uma máquina, o console cria a policy e atualiza a máquina no mesmo instante. Se a policy ainda não propagou no IAM, o console mostra `AccessDeniedException ... is not authorized to create managed-rule`. Basta salvar de novo depois de alguns segundos.

## Manter em dia com o console

A edição continua sendo pela UI. Depois de salvar uma mudança lá, traga-a para o repositório:

```powershell
uv run python scripts/stepfunctions_export.py           # grava os arquivos desta pasta
uv run python scripts/stepfunctions_export.py --check   # só compara; sai 1 se o console divergir do repositório
```

`tests/test_stepfunctions.py` roda no CI e confere, sem AWS:
- toda transição (`Next`) aponta para um estado que existe;
- toda Lambda invocada existe no `template.yaml` e a role tem permissão para invocá-la;
- a ingestão roda Bronze → Silver → Gold, e a Gold com `.sync`;
- o Map da Gold tem exatamente as tabelas do `catalog.TABLES`. Uma tabela nova na Gold quebra o teste até entrar no Map.

Para recriar a partir do repositório (por exemplo, numa conta nova), crie as roles com a trust policy e as policies do `config.json` e passe a definição:

```powershell
aws stepfunctions create-state-machine --name step-datalake-sales-gold --type STANDARD `
  --role-arn <arn-da-role> --definition file://infra/stepfunctions/step-datalake-sales-gold.asl.json
```

## Pendências

- **Payloads sem efeito:** o passo da Silver passa um `table_configs` no formato do curso, e o da Gold passa `"Hello from Step Functions!"`. As Lambdas do projeto ignoram os dois: a Silver só lê `full_refresh` e `tables` e tira as regras do `silver_config.py` ([ADR 0011](../../docs/adr/0011-silver-dirigida-por-configuracao.md)); a sub-máquina da Gold usa a lista fixa de tabelas. Trocar ambos por `{}` deixa a máquina fiel ao que acontece.
- **Log desligado:** as duas máquinas estão com o log em `OFF`. No nível `ERROR`, o custo é desprezível.
- **RDS:** a extração precisa do RDS ligado, e ele é pausado ao fim do dia ([ADR 0010](../../docs/adr/0010-protecoes-e-pausa-do-rds.md)). O agendamento das 00h ([`infra/scheduler/`](../scheduler/README.md)) não liga o RDS: na noite em que ele estiver parado, a execução falha no primeiro passo (decisão de 14/12/2026).
- **Custo:** cada execução completa usa menos de 30 transições, contra 4.000 gratuitas por mês no Standard.
