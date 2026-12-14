# ADR 0015: Alertas por evento no EventBridge e por métrica no CloudWatch, num tópico SNS só

- **Status:** Aceita e implantada em 14/12/2026, pela CLI e fora da stack SAM ([`infra/alertas/`](../../infra/alertas/README.md) e [`infra/cloudwatch/`](../../infra/cloudwatch/README.md#alarmes))
- **Data:** 2026-12-14
- **Contexto do pedido:** observabilidade da [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13) e melhoria 1 de [`melhorias-futuras.md`](../melhorias-futuras.md)

## Contexto

Desde 14/12/2026 o pipeline roda sozinho todo dia às 00h ([`infra/scheduler/`](../../infra/scheduler/README.md)). Sem alguém olhando o console, uma falha só seria vista no dia seguinte, ou nunca. O desenho de [`docs/observabilidade.md`](../observabilidade.md) previa alarmes do CloudWatch num tópico SNS, um por Lambda, um para o Step Functions e um de qualidade.

Na AWS, cinco serviços parecem fazer a mesma coisa, mas cada um responde a uma pergunta diferente:

| Serviço | Pergunta que responde | Gatilho | Quando avisa | Estado | Custo neste projeto | Uso aqui |
|---|---|---|---|---|---|---|
| **EventBridge (regra)** | *Algo aconteceu?* | Um **evento**: a mudança de status de uma execução, publicada pelo próprio serviço no barramento padrão | Na hora, uma vez por evento | Nenhum: cada evento é tratado sozinho | Eventos de serviços da AWS no barramento padrão não são cobrados | `ecom-dp-pipeline-falha`: execução do Step Functions com `FAILED`, `TIMED_OUT` ou `ABORTED` |
| **EventBridge Scheduler** | *Quando rodar?* | O relógio (cron com fuso) | Não avisa: **inicia** algo | Nenhum | 14 milhões de invocações gratuitas por mês; usamos ~30 | `ecom-dp-ingestao-diaria`: inicia a ingestão às 00h |
| **CloudWatch Alarms** | *Uma medida passou do limite?* | Uma **métrica** avaliada por período (soma, máximo, expressão) | Quando muda de estado: `OK` → `ALARM` | Tem: `OK`, `ALARM` e `INSUFFICIENT_DATA`, e só avisa na transição | 10 métricas de alarme gratuitas por mês; depois US$ 0,10 por métrica. Alarme com expressão paga cada métrica da expressão | 7 alarmes, 8 métricas (abaixo) |
| **CloudWatch Dashboard** | *Como está?* | Ninguém: é para olhar | Não avisa | Nenhum | 3 dashboards de até 50 métricas gratuitos | `ecom-dp-pipeline` ([`infra/cloudwatch/`](../../infra/cloudwatch/README.md)) |
| **SNS** | *Quem avisar?* | Uma publicação no tópico | Entrega a cada assinante (aqui, e-mail) | Nenhum | Volume de poucos e-mails por mês | `ecom-dp-alertas`: recebe da regra e dos alarmes |

A diferença que decide entre os dois que avisam: **o EventBridge reage a um fato**, e o alarme **reage a um número**. "A execução X falhou" é um fato com nome, erro e causa: o evento já traz tudo, e um alarme sobre a métrica `ExecutionsFailed` só diria "houve 1 falha nos últimos 5 minutos", sem dizer qual. Já "a Silver está demorando 80% do timeout" ou "a Silver removeu mais de 1% dos itens" não são eventos: nenhum serviço publica isso, só a métrica mostra.

## Decisão

**Fato vira regra do EventBridge; medida vira alarme do CloudWatch; os dois publicam no mesmo tópico SNS.**

- **Regra do EventBridge** `ecom-dp-pipeline-falha` para a execução do Step Functions que termina mal ([`infra/alertas/`](../../infra/alertas/README.md)). Ela substitui o alarme de Step Functions do desenho.
- **Alarmes do CloudWatch** ([`infra/cloudwatch/alarmes.json`](../../infra/cloudwatch/alarmes.json), aplicados por `scripts/cloudwatch_alarmes.py`, com `--check`) para o que só a métrica mostra:

| Alarme | Condição | Por que não é evento |
|---|---|---|
| `ecom-dp-lambda-erros` | Soma de `Errors` de **todas** as Lambdas da conta ≥ 1 em 5 min | Pega também a invocação direta, fora do Step Functions. Uma métrica só, a agregada da conta, no lugar de uma por Lambda |
| `ecom-dp-lambda-throttles` | Soma de `Throttles` da conta ≥ 1 em 5 min | As máquinas repetem `Lambda.TooManyRequestsException`: a execução termina bem e nenhum evento de falha sai. O limite da conta é 10 execuções simultâneas, e o Map da Gold usa 7 |
| `ecom-dp-<função>-perto-do-timeout` (3) | Duração máxima ≥ 80% do timeout do template (240 s na extração e na Gold, 96 s na Silver) | Aviso antes da falha: quando o timeout acontecer, a regra já avisa |
| `ecom-dp-scheduler-invocacao-perdida` | `InvocationDroppedCount` do grupo `default` ≥ 1 | Se o Scheduler desiste de iniciar a máquina, não há execução, e a regra do EventBridge não tem o que pegar |
| `ecom-dp-silver-itens-removidos` | `100 × RowsRemoved / RowsBronze` de `itens_pedido` > 1% numa hora | A Silver não falha por dado ruim ([ADR 0011](0011-silver-dirigida-por-configuracao.md)). O histórico é 0,34% (itens sem produto) |

- **Só o aviso de entrada em `ALARM`, sem o de volta a `OK`.** O pipeline roda uma vez por dia: sem dado, o alarme volta a `OK` minutos depois, e o e-mail de "normalizou" não diria nada.
- **Dado ausente não é falha** (`TreatMissingData: notBreaching`): passar o dia sem invocação é o normal.
- **Um tópico só.** A policy aceita a conta, a regra (`aws:SourceArn` exato) e os alarmes `ecom-dp-*` desta conta.

## Alternativas consideradas

- **Alarme do CloudWatch sobre `ExecutionsFailed`, como no desenho:** avisaria com atraso de um período e sem o nome da execução nem a causa. Custaria uma métrica de alarme por máquina.
- **Um alarme de erros por Lambda:** 3 métricas no lugar de 1. A regra do EventBridge já diz qual passo falhou, e a métrica agregada basta para a invocação direta.
- **Alarme de qualidade por tabela (`RowsRemoved` e `FieldsNullified` das 5 tabelas):** 10 métricas, o limite gratuito inteiro. Ficou o sinal mais grave, linha removida em `itens_pedido`, a única tabela que remove linha no histórico. Os campos anulados ficam no dashboard e no `data_quality_log`.
- **Alarme composto:** US$ 0,50 por mês cada, sem necessidade com 7 alarmes num tópico.
- **Lambda que lê o evento e formata o e-mail:** mais código e mais uma função para manter. O *input transformer* da regra já monta o texto.

## Consequências

- **Custo:** zero dentro do Free plan. São 8 das 10 métricas de alarme gratuitas (7 alarmes; o de qualidade usa 2). Sobram 2 para os próximos.
- **E-mails duplicados de propósito:** uma Lambda que falha dentro do pipeline gera o e-mail da regra (qual execução, com a causa) e o do alarme `ecom-dp-lambda-erros`. A falha da Gold gera ainda o e-mail da ingestão, que espera por ela.
- **Noites com o RDS parado:** a extração falha e chegam dois e-mails, o da regra e o de erros. Para pausar junto com o RDS, a tabela da [ADR 0010](0010-protecoes-e-pausa-do-rds.md) tem os comandos.
- **Fora da stack, como o resto da orquestração:** cada recurso sai de um arquivo versionado, com teste e, nos alarmes, `--check`. Levar tudo para o `template.yaml` segue na [#13](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/13).
- **Ainda sem cobertura:** o custo da conta (AWS Budget, melhoria 1) e os campos anulados por tabela.
