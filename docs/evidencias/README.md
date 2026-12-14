# Evidências dos deploys

Capturas de tela que provam o que está descrito no [README](../../README.md) e em [`docs/custos.md`](../custos.md). Salve cada imagem nesta pasta, em PNG, com o nome indicado. Região do console: **US East (Ohio), `us-east-2`**. Entre como `engenheiro-dados-igor`, nunca como root.

## Antes de tirar qualquer print

- **Nunca** mostre valores de segredos (senha do RDS, `.env`, `~/.aws/credentials`). No Secrets Manager, não clique em *Retrieve secret value*.
- Cubra o ID da conta (`208340744876`) e os IPs liberados no security group (`admin:casa`, `admin:trabalho`).
- No terminal, não deixe aparecer a saída de `aws configure export-credentials`.
- Os dados do OLTP são sintéticos, mas prefira mostrar a tabela de produtos (`erp_it_prod`), que não tem dados pessoais, e não a de clientes.

## Lista de prints

| # | Arquivo | Onde tirar | O que mostrar | Prova que |
|---|---|---|---|---|
| 1 | `01-sam-changeset.png` | Terminal, `sam deploy` antes de confirmar | Change set com só `Add` de `LambdaExtract` e `LambdaExtractRole` | O deploy não toca no RDS nem no bucket |
| 2 | `02-sam-deploy-concluido.png` | Terminal, fim do `sam deploy` | `Successfully created/updated stack` e os Outputs | O deploy funcionou |
| 3 | `03-cloudformation-recursos.png` | Console, CloudFormation → `ecom-dp-extract` → Resources | 2 recursos em `CREATE_COMPLETE` | A stack tem só a Lambda e a role |
| 4 | `04-cloudformation-eventos.png` | Console, mesma stack → Events | Sequência de eventos até `CREATE_COMPLETE` | O histórico do deploy |
| 5 | `05-lambda-configuracao.png` | Console, Lambda → `lambda_extract_bronze` → Configuration | Python 3.12, 512 MB, timeout 300 s, VPC, variáveis (`SECRET_NAME`, `DB_NAME`, `S3_BUCKET`) | A configuração que o template declara |
| 6 | `06-lambda-permissoes.png` | Console, Configuration → Permissions | Política: `s3:PutObject` só em `bronze/*` e leitura de um segredo | Menor privilégio |
| 7 | `07-invocacao.png` | Terminal, `aws lambda invoke` e `cat out.json` | `statusCode 200` e as 5 tabelas com `rows_extracted` | A extração funciona de ponta a ponta |
| 8 | `08-logs-report.png` | Console, CloudWatch → Log groups → `/aws/lambda/lambda_extract_bronze` | Linha `REPORT` (duração, tempo faturado, memória) | A base do custo por execução |
| 9 | `09-s3-bronze.png` | Console, S3 → `amnz-s3-datalake-ecommerce` → `bronze/` | As 5 pastas de tabela com um CSV cada, com tamanhos e datas | O resultado gravado |
| 10 | `10-s3-csv-amostra.png` | Console, S3 → CSV de `erp_it_prod` → Query with S3 Select ou *Open* | As primeiras linhas | O conteúdo é o do OLTP |
| 11 | `11-secrets-manager.png` | Console, Secrets Manager | Só o **nome** `prod/dataretail_rds/postgres` na lista | O segredo existe, sem expor valor |
| 12 | `12-vpc-endpoints.png` | Console, VPC → Endpoints | Interface (Secrets Manager) e Gateway (S3) | A rede sem NAT |
| 13 | `13-rds.png` | Console, RDS → Databases | `database-erp-postgres-rds-pipeline`, `Available`, `db.t4g.micro` | A fonte dos dados |
| 14 | `14-cost-explorer.png` | Console, Billing → Cost Explorer | Dezembro, agrupado por serviço (RDS, VPC, S3, Secrets Manager) | O custo medido |
| 15 | `15-creditos.png` | Console, Billing → Credits (ou Free plan) | Créditos restantes e expiração | O saldo e o prazo |
| 16 | `16-iam-guardrail.png` | Console, IAM → User groups → `data_aws_retail_rds` → Permissions | `AdministratorAccess` e `ecom-dp-free-plan-guardrail` | A conta não sai do Free plan |
| 17 | `17-ci-verde.png` | GitHub, PR #40 → Checks | `pre-commit` e `oltp-docker` em verde | Os testes e a qualidade |

## Deploy da Silver (08/12/2026)

| # | Arquivo | Onde tirar | O que mostrar | Prova que |
|---|---|---|---|---|
| 18 | `18-sam-changeset-silver.png` | Terminal, `sam deploy` | Change set só com `Add` de `LambdaSilverLogGroup`, `LambdaSilverRole` e `LambdaSilver` | O segundo deploy não altera a extração nem toca no RDS e no bucket |
| 19 | `19-cloudformation-recursos-silver.png` | Console, CloudFormation → `ecom-dp-extract` → Resources | 5 recursos, com a stack em `UPDATE_COMPLETE` | A stack tem as duas Lambdas |
| 20 | `20-lambda-silver-configuracao.png` | Console, Lambda → `lambda_silver` → Code (Runtime settings e Layers) e Configuration | Handler `pipeline.lambda_extract_silver.silver.handler`, Python 3.12, 512 MB, 120 s, layer AWSSDKPandas-Python312 e **sem VPC** | A configuração que o template declara |
| 21 | `21-lambda-silver-permissoes.png` | Console, Configuration → Permissions | Leitura em `bronze/*`, leitura, escrita e exclusão em `silver/*`, e listagem só nesses prefixos | Menor privilégio |
| 22 | `22-silver-invocacao.png` | Terminal, `aws lambda invoke` da Silver | Métricas por tabela (`rows_bronze`, `rows_silver`, flags) e a segunda execução com `files_read` zerado | A Silver é incremental e idempotente |
| 23 | `23-athena-silver.png` | Console, Athena, database `silver` | As 6 tabelas e uma consulta ao `data_quality_log` | A Silver é consultável |

A primeira execução foi em 08/12/2026, e os prints 22 e 23 já podem ser tirados.

## Orquestração e observabilidade (14/12/2026)

| # | Arquivo | Onde tirar | O que mostrar | Prova que |
|---|---|---|---|---|
| 24 | `24-cloudwatch-dashboard.png` | Console, CloudWatch → Dashboards → `ecom-dp-pipeline`, 2 semanas | Os 14 widgets: execuções do Step Functions, saúde das Lambdas e linhas por tabela da Silver e da Gold | O pipeline é observável num painel só. Capturado em 14/12/2026; a barra do console (com o ID da conta e a sessão) e o rodapé foram recortados |

Os prints 8, 14 e 15 sustentam os números de [`docs/custos.md`](../custos.md). Se o Cost Explorer ainda mostrar o dia do deploy incompleto, refaça o 14 no dia seguinte.

## Como referenciar no README

```markdown
![Stack criada pelo SAM](docs/evidencias/03-cloudformation-recursos.png)
```
