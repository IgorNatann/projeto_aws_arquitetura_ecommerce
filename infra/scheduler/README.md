# EventBridge Scheduler

Agendamento diário do pipeline. Criado em 14/12/2026 pela CLI a partir dos arquivos desta pasta, fora da stack SAM, como as máquinas de estado ([`infra/stepfunctions/`](../stepfunctions/README.md)). Levá-lo para o `template.yaml` segue na [#11](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/11).

| Arquivo | Conteúdo |
|---|---|
| `ingestao-diaria.json` | O agendamento `ecom-dp-ingestao-diaria`, no formato do `--cli-input-json` |
| `role-trust.json` | Trust policy da role `ecom-dp-scheduler-ingestao` |
| `role-policy.json` | Policy inline `start-step-datalake-ingestion` da mesma role |

## O agendamento

- **Quando:** todo dia às 00h de Brasília (`cron(0 0 * * ? *)` no fuso `America/Sao_Paulo`), sem janela flexível.
- **O quê:** inicia a `step-datalake-ingestion` com o input `{}`, que roda extração → Silver → Gold.
- **Retry:** até 2 novas tentativas, por até 1 hora, se o **início** da execução falhar (por exemplo, throttling). Uma falha **dentro** da máquina, como o RDS parado, não é repetida: ela aparece como execução `FAILED` no Step Functions.
- **Permissão:** a role só pode `states:StartExecution` nessa máquina. A trust policy aceita só o Scheduler desta conta, no grupo `default`. O Scheduler assume a role em nome do grupo, então o `aws:SourceArn` é o ARN do grupo, e não o do agendamento: com o ARN do agendamento, a criação falha com *The execution role you provide must allow AWS EventBridge Scheduler to assume the role*.

## RDS e pausa

A extração precisa do RDS ligado, e ele é pausado ao fim do dia ([ADR 0010](../../docs/adr/0010-protecoes-e-pausa-do-rds.md)). Decisão de 14/12/2026: o agendamento fica configurado mesmo assim. Na noite em que o RDS estiver parado, a execução falha no primeiro passo, sem custo além de algumas transições. Para pausar o agendamento junto com os outros serviços:

```powershell
aws scheduler update-schedule --cli-input-json file://infra/scheduler/ingestao-diaria.json --state DISABLED   # pausa
aws scheduler update-schedule --cli-input-json file://infra/scheduler/ingestao-diaria.json                    # volta ao State do arquivo (ENABLED)
```

## Custo

O Scheduler tem 14 milhões de invocações gratuitas por mês ([preços](https://aws.amazon.com/eventbridge/pricing/)); este agendamento usa cerca de 30. Cada execução usa cerca de 25 transições do Step Functions (Standard), ou 750 por mês, contra 4.000 gratuitas. O Amazon EventBridge está na [lista do Free plan](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html), e a documentação recomenda o Scheduler no lugar das regras agendadas, que chama de recurso legado.

## Recriar ou alterar

Mude o arquivo e aplique com a CLI; `tests/test_scheduler.py` confere o horário, o alvo, a permissão e a trust policy.

```powershell
aws iam create-role --role-name ecom-dp-scheduler-ingestao --assume-role-policy-document file://infra/scheduler/role-trust.json
aws iam put-role-policy --role-name ecom-dp-scheduler-ingestao --policy-name start-step-datalake-ingestion --policy-document file://infra/scheduler/role-policy.json
aws scheduler create-schedule --cli-input-json file://infra/scheduler/ingestao-diaria.json   # ou update-schedule, se já existir
```
