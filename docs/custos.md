# Custos: deploy, execução e infraestrutura ligada

Medição do primeiro deploy (07/12/2026), conta no Free plan, região `us-east-2`. Os valores **medidos** vêm do Cost Explorer e do log da Lambda. Os valores **estimados** usam preço de lista (x86, `us-east-2`) e devem ser conferidos nas páginas de preço da AWS antes de virarem número oficial. O Cost Explorer atrasa até 24 h, então o dia do deploy aparece incompleto.

## Resumo

| O que | Custo | Tipo |
|---|---|---|
| **Deploy** da stack SAM (uma vez) | ~US$ 0,0001 | estimado |
| **Uma execução** da extração | ~US$ 0,00004 | estimado, conferido com o log |
| **Infraestrutura ligada** (RDS, endpoint, IPv4, segredo) | ~US$ 43 por mês | estimado, conferido com o Cost Explorer |
| Uso bruto de 01 a 07/12 | US$ 2,26, todo abatido por créditos | medido |
| Créditos restantes em 07/12 | US$ 157,56 (expira em 03/06/2027) | medido |

O deploy e a execução custam frações de centavo. **O que consome os créditos é a infraestrutura que fica ligada o mês inteiro**, e ela já existia antes da Lambda.

## Custo do deploy

`sam deploy` cria uma stack do CloudFormation com uma Lambda e uma role, e envia o pacote para um bucket gerenciado do SAM.

| Item | Detalhe | Custo |
|---|---|---|
| CloudFormation | Tipos `AWS::*` não têm cobrança pelo serviço | 0 |
| Role IAM e função Lambda | Sem cobrança por existir | 0 |
| Bucket gerenciado do SAM (`aws-sam-cli-managed-default-…`) | 2 objetos, 2,9 MiB (zip de 3,0 MB com o `psycopg2` e o template) | ~US$ 0,00007 por mês de armazenamento |
| Requisições S3 do envio | 2 `PUT` | ~US$ 0,00001 |
| **Total do deploy** | | **~US$ 0,0001** |

Nada novo foi criado no RDS, no bucket do data lake, na VPC nem no segredo. A stack tem só dois recursos (`LambdaExtract` e `LambdaExtractRole`). O bucket gerenciado do SAM existe fora da stack e é reaproveitado nos próximos deploys.

## Custo de uma execução

Execução de 08/12/2026 às 00:04 UTC, lida da linha `REPORT` do CloudWatch Logs:

```
Duration: 435.77 ms   Billed Duration: 1009 ms   Memory Size: 512 MB
Max Memory Used: 104 MB   Init Duration: 572.83 ms
```

O tempo faturado (1009 ms) inclui o início a frio (573 ms).

| Item | Conta | USD |
|---|---|---|
| Lambda, tempo | 0,5 GB × 1,009 s = 0,5045 GB-s × US$ 0,0000166667 | 0,0000084 |
| Lambda, requisição | 1 × US$ 0,20 por milhão | 0,0000002 |
| Secrets Manager, leitura | 1 chamada × US$ 0,05 por 10 mil | 0,000005 |
| S3, gravação | 5 `PUT` × US$ 0,005 por mil | 0,000025 |
| S3, armazenamento dos CSVs | ~185 KiB (cerca de US$ 0,000004 por mês) | ~0 |
| Tráfego | RDS → Lambda na mesma VPC e S3 pelo Gateway Endpoint (gratuito) | ~0 |
| **Total por execução** | | **~0,00004** |

O que o Cost Explorer mostrou confere: a Lambda saiu como US$ 0, porque está dentro do nível gratuito (1 milhão de requisições e 400 mil GB-s por mês), e o Secrets Manager somou US$ 0,00002.

### Quanto custaria agendar

| Frequência | Execuções por mês | Custo estimado das execuções |
|---|---|---|
| Uma vez por dia | 30 | ~US$ 0,001 |
| A cada hora | 730 | ~US$ 0,03 |
| A cada 5 minutos | 8.640 | ~US$ 0,35 |

Os valores acima ignoram o nível gratuito da Lambda. Os CSVs não se sobrescrevem (cada execução grava arquivos novos com timestamp), então o armazenamento cresce a cada execução. Com 185 KiB por execução, 8.640 execuções somam cerca de 1,5 GB, o que custa centavos por mês no S3.

## Deploy da Silver (08/12/2026)

O segundo `sam deploy` acrescentou 3 recursos à stack `ecom-dp-extract`, sem alterar nada do que já existia:
- `LambdaSilver`: a função `lambda_silver`;
- `LambdaSilverRole`: a role da função;
- `LambdaSilverLogGroup`: o log group, com retenção de 14 dias.

| Item | Detalhe | Custo |
|---|---|---|
| Função, role e log group | Sem cobrança por existir | 0 |
| Pacote da função | ~107 KB. O pandas e o pyarrow vêm da layer gerenciada AWS SDK for pandas, que não é cobrada | ~0 |
| Bucket gerenciado do SAM | Mais um zip e o template novo | ~US$ 0,00001 |
| **Total do deploy** | | **~US$ 0,0001** |

**Custo fixo:** zero. A Silver roda **fora da VPC**: lê e grava no S3 pela rede pública da AWS e não usa o Interface Endpoint, o RDS nem o segredo. Ela não acrescenta nenhum custo por hora.

**Primeira execução (08/12/2026, 19:52 UTC), lida da linha `REPORT`:**

```
Duration: 5874.56 ms   Billed Duration: 8628 ms   Memory Size: 512 MB
Max Memory Used: 215 MB   Init Duration: 2753.28 ms
```

O início a frio (2,75 s) vem da importação do pandas e do pyarrow da layer.

| Item | Conta | USD |
|---|---|---|
| Lambda, tempo | 0,5 GB × 8,628 s = 4,314 GB-s × US$ 0,0000166667 | 0,000072 |
| Lambda, requisição | 1 × US$ 0,20 por milhão | 0,0000002 |
| S3, gravações e listagens | ~65 requisições: 54 objetos em `silver/`, mais watermarks e listagens, × US$ 0,005 por mil | ~0,00033 |
| S3, leituras | ~15 `GET` × US$ 0,0004 por mil | ~0,000006 |
| **Total da primeira execução** | | **~0,0004** |

- **Execução sem arquivo novo** (a segunda, às 19:54): 273 ms faturados, sem início a frio. Só lê os watermarks, ~US$ 0,00005.
- **Athena:** US$ 5 por TB lido, com mínimo de 10 MB por consulta. Sobre a Silver, que tem kB, é ~US$ 0,00005 por consulta. As 6 DDLs e as 10 consultas de validação custaram menos de US$ 0,001.

## Infraestrutura ligada (o custo que pesa)

A extração dura cerca de 1 segundo, mas o RDS e o endpoint cobram por hora, o mês inteiro, mesmo sem nenhuma execução.

| Item | Como cobra | USD por mês (730 h) |
|---|---|---|
| Interface Endpoint do Secrets Manager | 3 AZs × US$ 0,01 por hora | ~21,9 → **0** (apagado em 10/12) |
| RDS `db.t4g.micro` com 20 GB gp2 | ~US$ 0,024 por hora (medido) | ~17,4 |
| IPv4 público do RDS | US$ 0,005 por hora | ~3,7 |
| Secrets Manager (1 segredo) | Por segredo ao mês | 0,40 |
| **Total** | | **~43 → ~21** (−51%) |

Medido de 01 a 07/12: RDS US$ 1,79, VPC US$ 0,47 (IPv4 do RDS e o endpoint criado em 07/12), S3 US$ 0,0006, Secrets Manager US$ 0,00002, Lambda US$ 0. Total bruto US$ 2,26, créditos −US$ 2,26, líquido US$ 0.

- A execução custa cerca de **1 milionésimo** do que a infraestrutura ligada custa por mês.
- No ritmo de ~US$ 43 por mês, os US$ 157,56 duram cerca de 3,7 meses, antes da expiração de 03/06/2027.
- **Aplicado em 08/12 ([ADR 0010](adr/0010-protecoes-e-pausa-do-rds.md)):** pausa diária do RDS ao fim do dia (`aws rds stop-db-instance`; religa sozinho após 7 dias). Parado, o RDS não cobra instância nem IPv4; o disco de 20 GB continua cobrando. O disco não cresce sozinho (autoescala desligada).
- **Aplicado em 10/12 ([ADR 0014](adr/0014-autenticacao-iam-do-rds-na-extracao.md#resultado-do-rollout-10122026)):** a extração entra no RDS com autenticação IAM, e o **Interface Endpoint foi apagado**: ~US$ 21,9 por mês a menos, e o total cai de ~US$ 43 para ~US$ 21 (−51%). Nesse ritmo, os créditos cobrem o projeto até a expiração. O segredo ficou só para a administração (US$ 0,40). Deixar o endpoint em uma só AZ ([#46](https://github.com/IgorNatann/projeto_aws_arquitetura_ecommerce/issues/46), ~US$ 7,3 por mês) foi descartado. A execução também deixa de pagar a leitura do segredo (US$ 0,000005).
- **Ainda não aplicadas:**
  - declarar o log group da extração no template com retenção de 14 dias, porque hoje a retenção é infinita. O da Silver já nasceu no template com 14 dias.
- Não há alerta de orçamento. O AWS Budget que o Terraform criava foi removido junto com ele.

## Como reconferir

O relatório diário fica em [`custos/`](custos/), gerado por [`scripts/relatorio_custos.py`](../scripts/relatorio_custos.py) e pela skill `relatorio-custos`. O primeiro é o [relatório de 09/12/2026](custos/relatorio-custos-2026-12-09.md). À mão:

```bash
# Custo por serviço (cada chamada do Cost Explorer custa US$ 0,01)
aws ce get-cost-and-usage --time-period Start=2026-12-01,End=2026-12-08 --granularity MONTHLY --metrics UnblendedCost --group-by Type=DIMENSION,Key=SERVICE
# Créditos restantes e expiração do Free plan
aws freetier get-account-plan-state --region us-east-1
# Duração e memória de uma execução
aws logs filter-log-events --region us-east-2 --log-group-name /aws/lambda/lambda_extract_bronze --filter-pattern REPORT
aws logs filter-log-events --region us-east-2 --log-group-name /aws/lambda/lambda_silver --filter-pattern REPORT
```
