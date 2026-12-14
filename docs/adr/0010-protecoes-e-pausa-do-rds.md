# ADR 0010: Proteções do RDS pela CLI e pausa diária dos serviços

- **Status:** Aceita
- **Data:** 2026-12-08

## Contexto

O RDS `database-erp-postgres-rds-pipeline` foi criado no console com dois padrões arriscados para um banco que guarda os dados do projeto numa conta no Free plan:

- **Autoescala de disco até 1000 GB.** Os 20 GB contratados poderiam crescer sozinhos e passar a cobrar armazenamento acima do Free plan, consumindo créditos sem aviso.
- **Sem proteção contra exclusão.** Um `delete-db-instance` ou um clique errado no console apagaria o banco.

A [ADR 0007](0007-adocao-do-rds-e-do-s3-existentes.md) previa corrigir as duas coisas no `apply` do Terraform, que nunca chegou a rodar. Com a [ADR 0009](0009-sam-no-lugar-do-terraform.md), o RDS ficou fora da stack SAM, e nenhuma ferramenta de infraestrutura cuida mais dele.

O custo também pesa: a infraestrutura ligada o mês todo custa ~US$ 43, contra US$ 157,56 de créditos ([custos](../custos.md)).

## Decisão

**Proteções aplicadas pela AWS CLI em 08/12/2026**, sem reboot e sem mudar dados:

```bash
aws rds modify-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline \
  --max-allocated-storage 20 --deletion-protection --apply-immediately --region us-east-2
```

| Configuração | Antes | Depois |
|---|---|---|
| Autoescala de disco (`MaxAllocatedStorage`) | até 1000 GB | desligada (igualar ao disco alocado, 20 GB, desliga a autoescala) |
| Proteção contra exclusão | desligada | ligada |

O RDS continua fora da stack SAM. Mudanças de configuração do RDS são feitas pela CLI e registradas aqui ou num ADR novo. Ver as exceções no [`CLAUDE.md`](../../CLAUDE.md).

**Pausa diária:** ao fim do dia de trabalho, o que pode ser pausado é pausado.

| Recurso | Como pausar | Observação |
|---|---|---|
| RDS | `aws rds stop-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline` | Parado, não cobra instância nem IPv4 público; o disco (20 GB) continua cobrando. A AWS religa sozinho depois de 7 dias. A proteção contra exclusão não impede parar. |
| Lambda | Nada a fazer | Só cobra quando executa. |
| Alarme `ecom-dp-lambda-erros` (desde 14/12/2026) | `aws cloudwatch disable-alarm-actions --alarm-names ecom-dp-lambda-erros` | Não cobra (Free Tier de alarmes). Com o RDS parado, a falha da extração também dispara este alarme. Para voltar: `enable-alarm-actions` ([ADR 0015](0015-alertas-eventbridge-e-alarmes-cloudwatch.md)). |
| Alerta `ecom-dp-pipeline-falha` (desde 14/12/2026) | `aws events disable-rule --name ecom-dp-pipeline-falha` | Não cobra. Com o agendamento ligado e o RDS parado, manda um e-mail por noite com a falha da extração. Pausar junto com o agendamento evita o aviso esperado ([`infra/alertas/`](../../infra/alertas/README.md)). |
| Agendamento `ecom-dp-ingestao-diaria` (desde 14/12/2026) | `aws scheduler update-schedule --cli-input-json file://infra/scheduler/ingestao-diaria.json --state DISABLED` | Não cobra (Free Tier do Scheduler). Ligado, ele inicia o pipeline às 00h; com o RDS parado, a execução falha no primeiro passo, sem custo relevante. Pausar evita a execução com falha ([`infra/scheduler/`](../../infra/scheduler/README.md)). |
| Interface Endpoint do Secrets Manager | **Não pausa**: só existe ou não existe | Cobra por hora em cada AZ. Reduzir o custo exige apagar e recriar, ou deixar numa AZ só ([#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46)). **Apagado em 10/12/2026** ([ADR 0014](0014-autenticacao-iam-do-rds-na-extracao.md)). |

No dia seguinte: `aws rds start-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline`, e só depois rodar a extração. Se o agendamento foi pausado, reative-o com `aws scheduler update-schedule --cli-input-json file://infra/scheduler/ingestao-diaria.json`.

## Alternativas consideradas

- **Colocar o RDS na stack SAM:** daria controle declarativo, mas um `sam delete` poderia apagar o banco, e importar uma instância existente no CloudFormation é frágil. A [ADR 0009](0009-sam-no-lugar-do-terraform.md) deixa os dados reais fora da stack de propósito.
- **Corrigir pelo console:** mesmo efeito, mas sem comando reproduzível para registrar.
- **Manter a autoescala com limite baixo** (por exemplo, 30 GB): ainda permitiria sair dos 20 GB sem decisão consciente.

## Consequências

- **Disco:** se o banco encher os 20 GB, as escritas falham em vez de o disco crescer. Aumentar o disco é uma decisão manual (`--allocated-storage`), que passa a cobrar acima do Free plan.
- **Excluir o RDS:** exige antes `--no-deletion-protection`, de propósito.
- **Pausa diária:** reduz o custo do RDS e do IPv4. O endpoint continua sendo o maior custo fixo enquanto existir.
- **Drift:** como o RDS não está em código, a configuração dele só é conferida com `aws rds describe-db-instances`. O comando de conferência está na skill `aws-cli-consultor`.
