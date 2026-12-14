# Teste ponta a ponta do pipeline

Roteiro para testar o pipeline na AWS com dados novos na origem: inserir dados no RDS, rodar extração → Silver → Gold e conferir no Athena que as camadas fecham entre si. As execuções de 11/12/2026 (Lambda por Lambda) e de 14/12/2026 (pelo Step Functions) estão registradas no fim.

**O que o teste prova:**
- a extração entra no RDS com o `etl_reader` por token IAM ([ADR 0014](adr/0014-autenticacao-iam-do-rds-na-extracao.md));
- a Silver lê só o arquivo novo de cada tabela (watermark) e não duplica chaves ([ADR 0011](adr/0011-silver-dirigida-por-configuracao.md));
- uma linha que muda na origem é atualizada na Silver, e não duplicada (upsert pela chave);
- a Gold fecha com a Silver no grão de cada tabela ([ADR 0012](adr/0012-gold-star-schema-em-lambda.md)).

**Custo:** frações de centavo (Lambda, S3 e Athena). O que pesa é o RDS ligado: pause-o no fim do dia ([ADR 0010](adr/0010-protecoes-e-pausa-do-rds.md)).

## Pré-requisitos

- RDS ligado: `aws rds start-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline` (leva alguns minutos para ficar `available`).
- IP da máquina liberado no RDS: `uv run python scripts/rds_acesso_ip.py --listar` e, se faltar, `--nome <maquina>`.
- `.env` com a conexão do RDS ([`docs/acesso-a-conta.md`](acesso-a-conta.md)). Nunca exiba o conteúdo dele.

## 1. Inserir dados novos no RDS

A função `rds_erp_ecommerce.gerar_dados_pedidos()` ([`sql/oltp/05_fn_gerar_dados_pedidos.sql`](../sql/oltp/05_fn_gerar_dados_pedidos.sql)) acrescenta **500 pedidos** a cada chamada, com itens e pagamentos, e repete as inconsistências propositais da carga original ([`sql/oltp/README.md`](../sql/oltp/README.md)). As chaves são `SERIAL`, então não há conflito com o que já existe.

No DBeaver ou no `psql`, numa transação só:

```sql
BEGIN;
SET search_path TO rds_erp_ecommerce;

SELECT count(*) FROM erp_ov_cabe;  -- antes

-- +500 pedidos, com itens e pagamentos
SELECT gerar_dados_pedidos();

-- Uma linha que muda na origem, para testar o upsert da Silver
UPDATE erp_ov_cabe
SET cd_status = 'PAGO'
WHERE nr_ov = (SELECT min(nr_ov) FROM erp_ov_cabe WHERE upper(cd_status) = 'PENDENTE')
RETURNING nr_ov;  -- anote o pedido alterado

SELECT count(*) FROM erp_ov_cabe;  -- depois: +500
COMMIT;
```

A carga não é idempotente: cada chamada soma mais 500 pedidos. Cada chamada também cria **5 itens sem produto**, que a Silver remove e registra no log de qualidade (EDA-004).

## 2. Rodar o pipeline

**Pelo Step Functions (desde 14/12/2026):** uma execução da máquina `step-datalake-ingestion` roda extração → Silver → Gold e espera a Gold terminar ([`infra/stepfunctions/`](../infra/stepfunctions/README.md)):

```powershell
aws stepfunctions start-execution --state-machine-arn arn:aws:states:us-east-2:208340744876:stateMachine:step-datalake-ingestion --input '{}'
```

O retorno de cada passo fica no histórico da execução (console ou `aws stepfunctions get-execution-history`), com os mesmos campos descritos abaixo.

**Lambda por Lambda** (para depurar uma etapa), na ordem, esperando cada uma terminar (`payload.json` com `{}`):

```powershell
aws lambda invoke --function-name lambda_extract_bronze --cli-binary-format raw-in-base64-out --payload fileb://payload.json --log-type Tail out-extract.json
aws lambda invoke --function-name lambda_silver --cli-binary-format raw-in-base64-out --payload fileb://payload.json --log-type Tail out-silver.json
```

A Gold roda **uma tabela por invocação** (`{"table": "<tabela>"}`). Cada tabela lê só a Silver, então a ordem entre elas não importa:

```powershell
foreach ($t in 'dim_date','dim_customer','dim_product','dim_canal','dim_pagamento','fact_sales','fact_inventory') {
  ('{"table": "' + $t + '"}') | Out-File -Encoding ascii payload-gold.json
  aws lambda invoke --function-name lambda_gold --cli-binary-format raw-in-base64-out --payload fileb://payload-gold.json "out-$t.json"
}
```

O que olhar no retorno:
- **Extração:** `rows_extracted` por tabela igual à contagem no RDS. O log mostra `usuario etl_reader, auth IAM`.
- **Silver:** `files_read` com **um** arquivo por tabela (só o novo), `rows_silver` e as `flags`.
- **Gold:** `rows_written` por tabela. A `fact_inventory` é `append` e ganha um snapshot por data de extração.

## 3. Conferir no Athena

Pelo console, ou pela CLI com o local dos resultados. O workgroup `primary` não tem local configurado, então pela CLI passe `--result-configuration OutputLocation=s3://amnz-s3-datalake-ecommerce/athena-results/`.

```sql
-- Sem duplicata: linhas = chaves
SELECT count(*), count(DISTINCT id_pedido) FROM silver.pedidos;

-- O upsert aplicou a mudança (use o pedido anotado no passo 1)
SELECT status FROM silver.pedidos WHERE id_pedido = 39;

-- Grão da fact_sales: um item de pedido pago
SELECT count(*) FROM silver.itens_pedido i
JOIN silver.pedidos p ON p.id_pedido = i.id_pedido
WHERE p.status = 'PAGO';
SELECT count(*), count(DISTINCT sale_key) FROM gold.fact_sales;  -- os dois iguais ao número acima

-- Um snapshot de estoque por data de extração
SELECT date_key, count(*) FROM gold.fact_inventory GROUP BY 1 ORDER BY 1;
```

Por fim, pause o RDS: `aws rds stop-db-instance --db-instance-identifier database-erp-postgres-rds-pipeline`.

## Execução de 11/12/2026

Primeira execução, logo depois do merge da autenticação IAM (`v0.7.0`). O deploy a partir da `main` gerou um change set sem mudanças: o que estava publicado era o mesmo código.

**Carga no RDS** (uma chamada da função e o pedido 39 de `PENDENTE` para `PAGO`):

| Tabela | Antes | Depois | Diferença |
|---|---:|---:|---:|
| `erp_hp_clie` | 49 | 49 | 0 |
| `erp_it_prod` | 30 | 30 | 0 |
| `erp_ov_cabe` | 500 | 1000 | +500 |
| `erp_ov_item` | 1485 | 2958 | +1473 |
| `erp_fn_pgto` | 1384 | 2664 | +1280 |

**Pipeline:**

| Etapa | Duração | Memória | Resultado |
|---|---:|---:|---|
| Extração | 2,3 s | 110 MB | 5 CSVs: 49, 30, 1000, 2958 e 2664 linhas, como `etl_reader` por token IAM |
| Silver | 16,2 s | 225 MB | 1 arquivo lido por tabela. 1000 pedidos, 2664 pagamentos e 2948 itens (10 sem produto removidos e no log) |
| Gold | 0,2 a 4,8 s por tabela | até 222 MB | 7 tabelas sem erro. `fact_sales` com 1870 linhas e `fact_inventory` com +30 (snapshot de 11/12) |

Flags da Silver em `pedidos`: `sem_pagamento` 24, `pedido_antes_do_cadastro` 390, `desconto_maior_que_total` 7, `parcelas_em_boleto` 124 e `data_ambigua` 127. Em `clientes`, `documento_dv_invalido` 48.

**Conferência no Athena:**
- `silver.pedidos`: 1000 linhas e 1000 chaves distintas;
- pedido 39 com status `PAGO`, sem linha duplicada;
- itens de pedidos `PAGO` na Silver: 1870, igual às 1870 linhas e 1870 chaves da `gold.fact_sales`;
- `gold.fact_inventory`: 30 produtos em 08/12 e 30 em 11/12.

**Custo:** a rodada inteira custou frações de centavo: 9 invocações de Lambda, poucas centenas de requisições ao S3 e 5 consultas no Athena, cada uma cobrada pelo mínimo de 10 MB.

## Execução de 14/12/2026, pelo Step Functions

Primeira execução das duas máquinas de estado, criadas no console e versionadas em [`infra/stepfunctions/`](../infra/stepfunctions/README.md). Sem dado novo no RDS: o objetivo era provar o encadeamento.

| Execução | Duração | Resultado |
|---|---:|---|
| `step-datalake-sales-gold` (sozinha) | 8,4 s | `SUCCEEDED`. As 7 tabelas em paralelo no Map: `fact_sales` com 1870 linhas e `fact_inventory` com +30 (foto de 14/12) |
| `step-datalake-ingestion` | 29,3 s | `SUCCEEDED`, com os três passos abaixo |

| Passo da ingestão | Duração | Resultado |
|---|---:|---|
| `lambda_bronze` | 7,4 s | 5 CSVs: 49, 30, 1000, 2958 e 2664 linhas |
| `lambda_silver_teste` | 17,1 s | Um arquivo novo lido por tabela. 1000 pedidos, 2664 pagamentos e 2948 itens (10 sem produto removidos e no log) |
| `StartExecution Gold` (`.sync:2`) | 4,8 s | Sub-execução `SUCCEEDED`, com as mesmas 7 tabelas e 1870 linhas na `fact_sales` |

Os números repetem os de 11/12, como esperado sem dado novo: a Bronze ganhou um snapshot, e a Silver e a Gold saíram iguais. A primeira tentativa de salvar o passo da Gold no console falhou com `AccessDeniedException ... not authorized to create managed-rule`, porque a policy recém-criada ainda não tinha propagado; salvar de novo resolveu.

**Custo:** frações de centavo. São cerca de 25 transições de estado, contra 4.000 gratuitas por mês. O que pesou foi o RDS ligado durante o teste.
