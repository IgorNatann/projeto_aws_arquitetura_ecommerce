# Evidências

Capturas da plataforma rodando na AWS, que provam o que o [README](../../README.md) descreve. Região do console: **US East (Ohio), `us-east-2`**. Entre como `engenheiro-dados-igor`, nunca como root.

## Antes de tirar qualquer print

- **Nunca** mostre valores de segredos (senha do RDS, `.env`, `~/.aws/credentials`).
- Recorte a barra superior do console, que mostra o ID da conta e a sessão, e cubra os IPs liberados no security group (`admin:casa`, `admin:trabalho`).
- No e-mail de alerta, cubra o endereço do destinatário.
- Os dados do OLTP são sintéticos, mas prefira mostrar produtos e agregados, e não a tabela de clientes.

## Capturas

Resultados de consulta do Athena ficam em CSV (exportado do editor), e não em print: o texto é pesquisável e o README os mostra como tabela.

| # | Arquivo | Onde | O que mostra | Prova que |
|---|---|---|---|---|
| 24 | [`24-cloudwatch-dashboard.png`](24-cloudwatch-dashboard.png) | CloudWatch → Dashboards → `ecom-dp-pipeline`, 2 semanas | Os 14 widgets: execuções do Step Functions, saúde das Lambdas e linhas por tabela | O pipeline é observável num painel só (14/12/2026) |
| 25 | [`25-step-functions-ingestao.png`](25-step-functions-ingestao.png) e [`-tabela`](25-step-functions-ingestao-tabela.png) | Step Functions → `step-datalake-ingestion` → execução `portfolio-20261215` | Os três passos com êxito: extração 8,7 s, Silver 16,9 s e Gold 9,7 s | Extração → Silver → Gold rodam encadeadas, sem intervenção (15/12/2026) |
| 26 | [`26-step-functions-gold.png`](26-step-functions-gold.png) e [`-tabela`](26-step-functions-gold-tabela.png) | Step Functions → `step-datalake-sales-gold` → execução filha da mesma rodada | O Map `MapTables` com as 7 iterações com êxito, em 7,9 s | A Gold é construída em paralelo |
| 27 | [`27-athena-receita-mensal.csv`](27-athena-receita-mensal.csv) | Athena, database `gold`, consulta [`02_receita_mensal.sql`](../queries/gold/02_receita_mensal.sql) | Pedidos pagos e receita líquida por mês, de 2023 a 2024 | A Gold responde a pergunta de negócio |
| 28 | [`28-athena-log-qualidade.csv`](28-athena-log-qualidade.csv) | Athena, database `silver`, consulta [`01_log_qualidade.sql`](../queries/silver/01_log_qualidade.sql) | O que a Silver removeu ou anulou na última execução | Nenhum dado some sem registro |
| 29 | [`29-s3-camadas.png`](29-s3-camadas.png) | S3 → `amnz-s3-datalake-ecommerce` | As pastas `bronze/`, `silver/` e `gold/` (e `athena-results/`) | O data lake em camadas |

**Ainda não capturado:** o e-mail de alerta do tópico `ecom-dp-alertas`. Quando houver um, salve como `30-email-alerta.png`, com o destinatário coberto.

## Como referenciar no README

```markdown
![Execução da ingestão no Step Functions](docs/evidencias/25-step-functions-ingestao.png)
```
