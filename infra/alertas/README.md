# Alertas por e-mail

Aviso por e-mail quando o pipeline falha. Criado em 14/12/2026 pela CLI a partir dos arquivos desta pasta, fora da stack SAM, como o Step Functions, o agendamento e o dashboard. Levá-lo para o `template.yaml` segue na [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13).

| Recurso | Arquivo | O que faz |
|---|---|---|
| Regra do EventBridge `ecom-dp-pipeline-falha` (barramento padrão) | `rule-pattern.json` | Pega toda execução da `step-datalake-ingestion` e da `step-datalake-sales-gold` que termina em `FAILED`, `TIMED_OUT` ou `ABORTED` |
| Alvo da regra | `rule-targets.json` | Manda ao tópico uma mensagem em texto, com a máquina, a execução, o erro, a causa e o link do console |
| Tópico SNS `ecom-dp-alertas` | `topic-policy.json` | Só a conta, essa regra e os alarmes `ecom-dp-*` do CloudWatch publicam nele. Uma assinatura por e-mail |

O que a regra cobre: qualquer falha dentro das máquinas, como Lambda com erro, timeout ou o RDS parado (a extração falha por timeout de conexão). A falha da Gold dispara dois e-mails: um da `step-datalake-sales-gold` e outro da ingestão, que espera por ela. O que ela não cobre: o agendamento não conseguir iniciar a máquina, que o Scheduler só repete ([`infra/scheduler/`](../scheduler/README.md)), e problemas de qualidade, que não falham a Silver. Esses casos ficam com os alarmes do CloudWatch, que avisam no mesmo tópico ([alarmes](../cloudwatch/README.md#alarmes), [ADR 0015](../../docs/adr/0015-alertas-eventbridge-e-alarmes-cloudwatch.md)).

## Decisões

- **EventBridge, e não alarme do CloudWatch:** o Step Functions publica a mudança de status de cada execução no barramento padrão. A regra reage à execução que falhou, na hora, sem métrica, sem período de avaliação e sem custo de alarme.
- **Sem criptografia SSE no tópico:** a chave gerenciada `aws/sns` impede o EventBridge de publicar, uma chave própria custaria US$ 1 por mês, e a mensagem não tem dado do negócio ([observabilidade](../../docs/observabilidade.md#notificação-por-e-mail)).
- **O e-mail não é versionado:** ele entra só no comando de assinatura. O teste falha se algum arquivo desta pasta tiver um endereço.

## Custo

Dentro do Free plan: o SNS e o EventBridge estão na [lista](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html), os eventos de serviços da AWS entram no barramento padrão sem custo, e o volume esperado é de poucos e-mails por mês, um por execução com falha.

## Teste de 14/12/2026

- `aws events test-event-pattern`: a regra casa com `FAILED`, `TIMED_OUT` e `ABORTED` nas duas máquinas e ignora `SUCCEEDED`, `RUNNING` e outras máquinas.
- Ponta a ponta: a execução `teste-alerta-20261214-200702` da `step-datalake-sales-gold` foi iniciada e abortada de propósito. A regra foi invocada uma vez, sem falha, e o SNS publicou e entregou o e-mail, sem falha de entrega. O e-mail chegou na caixa de entrada.

## Aplicar ou alterar

Mude o arquivo e aplique; `tests/test_alertas.py` confere a regra contra as máquinas versionadas, o alvo, a policy e a ausência de e-mail. No Windows, defina `AWS_CLI_FILE_ENCODING=UTF-8` antes ([dashboard](../cloudwatch/README.md#alterar)).

```powershell
$env:AWS_CLI_FILE_ENCODING = "UTF-8"
aws sns create-topic --name ecom-dp-alertas --tags Key=projeto,Value=ecom-dp
aws sns set-topic-attributes --topic-arn arn:aws:sns:us-east-2:208340744876:ecom-dp-alertas --attribute-name Policy --attribute-value file://infra/alertas/topic-policy.json
aws events put-rule --name ecom-dp-pipeline-falha --event-pattern file://infra/alertas/rule-pattern.json --state ENABLED
aws events put-targets --rule ecom-dp-pipeline-falha --targets file://infra/alertas/rule-targets.json
aws sns subscribe --topic-arn arn:aws:sns:us-east-2:208340744876:ecom-dp-alertas --protocol email --notification-endpoint <seu e-mail>
```

A AWS envia um e-mail de confirmação, e a assinatura só vale depois do clique no link. Para conferir a regra sem esperar uma falha: `aws events test-event-pattern`, com um evento de exemplo. Máquina nova entra também na regra: o teste falha até ela entrar.

Para pausar os alertas junto com os outros serviços: `aws events disable-rule --name ecom-dp-pipeline-falha` (e `enable-rule` para voltar).
