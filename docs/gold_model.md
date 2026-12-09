# Modelo da Gold: star schema sobre a Silver

Este documento descreve a Gold implementada pela Lambda `lambda_gold` ([`src/pipeline/lambda_transform_gold/`](../src/pipeline/lambda_transform_gold/)). Ele segue o Passo 3 do prompt de modelagem da aula "Modelando a Gold":

1. a linhagem Silver → Gold;
2. a definição de cada tabela;
3. como cada tabela é criada;
4. qual tabela responde cada pergunta de negócio.

As decisões estão no [ADR 0012](adr/0012-gold-star-schema-em-lambda.md). O prompt usado para gerar o código está em [`prompts/gold_prompt.txt`](../prompts/gold_prompt.txt).

**Nomes.** As tabelas usam os nomes do curso (`dim_customer`, `fact_sales`...). As colunas usam os nomes da Silver do projeto (`id_cliente`, `quantidade`, `receita_liquida`...). A tradução dos nomes do curso está em [`curso-vs-projeto.md`](curso-vs-projeto.md).

## 1. Linhagem Silver → Gold

```
silver.clientes ────────────────────────────────► gold.dim_customer
silver.produtos ──────────┬─────────────────────► gold.dim_product
                          └── ativos, por dia ──► gold.fact_inventory   (APPEND)
silver.pedidos ───────────┬── canal distinto ───► gold.dim_canal
                          ├── forma distinta ───► gold.dim_pagamento
                          └── status = 'PAGO' ┐
silver.itens_pedido ──────────────────────────┴─► gold.fact_sales       (item × pedido pago)
(gerada por código, 2020 a 2030) ───────────────► gold.dim_date

gold.fact_sales × dim_canal   × dim_date ───────► gold.fact_channel_performance  (view)
gold.fact_sales × dim_product × dim_date ───────► gold.fact_product_performance  (view)
```

`silver.pagamentos` não entra na Gold: a data e a forma de pagamento vêm do cabeçalho do pedido. A falta de pagamento vira a flag `sem_pagamento` (EDA-001).

### Esquema estrela

```
                          dim_date
                          (date_key)
                              │
dim_customer ───────── fact_sales ───────── dim_product ──── fact_inventory
(customer_key)     (item de pedido PAGO)    (product_key)    (produto × dia)
                      │           │                               │
                 dim_canal   dim_pagamento                     dim_date
                (canal_key) (pagamento_key)
```

## 2. Tabelas

O schema exato (nomes, tipos e comentários) está no contrato [`gold.json`](../src/pipeline/contracts/gold.json). Esta seção traz a origem e as regras.

### Chaves

- **`customer_key` e `product_key`:** a própria chave natural (`id_cliente`, `id_produto`), como na aula. São estáveis entre reconstruções sem tabela de controle.
- **`canal_key` e `pagamento_key`:** a posição do valor no domínio que a Silver aceita (`silver_config.py`), começando em 1. Por exemplo, `WEBSITE = 1`, `APP_MOBILE = 2`, `BOLETO = 1` e `PIX = 4`. A ordem é fixa e um teste confere com a Silver. Valor novo no domínio entra no fim, para as chaves existentes não mudarem. Valor fora do domínio faz a Lambda falhar: seria uma quebra do contrato da Silver.
- **`date_key`:** `AAAAMMDD`, inteiro.
- **Membro desconhecido `-1`** em toda dimensão. O fato com referência ausente (`cliente_inexistente`, `produto_inexistente`, canal ou forma nulos, data nula) aponta para ele. Assim o fato não perde linha, e a receita fecha com a Silver.

### `dim_date`

Gerada por código (`transform.build_dim_date`), de 2020 a 2030 por padrão. O evento aceita `start_year` e `end_year`.

| Coluna | Regra |
|---|---|
| `date_key` | `AAAAMMDD` |
| `full_date`, `year`, `quarter`, `month`, `day` | Partes da data |
| `month_name`, `day_name` | Em português (`Março`, `Segunda-feira`) |
| `is_weekend` | Sábado ou domingo |
| `week_of_year` | Semana ISO |
| `is_holiday`, `holiday_name` | Feriado nacional |
| `is_business_day` | Nem fim de semana nem feriado |

Os feriados nacionais considerados são:

- **Fixos:** 01/01, 21/04, 01/05, 07/09, 12/10, 02/11, 15/11, 20/11 e 25/12. O 20/11 (Consciência Negra) é nacional a partir de 2024, pela Lei 14.759/2023.
- **Móvel:** a Sexta-feira Santa, dois dias antes da Páscoa (algoritmo de Meeus/Jones/Butcher).
- **Fora da lista:** Carnaval e Corpus Christi, que são ponto facultativo, além dos feriados estaduais e municipais.

### `dim_customer`

Origem: `silver.clientes`. É SCD tipo 1, com o estado atual.

| Coluna | Origem |
|---|---|
| `customer_key`, `id_cliente` | `id_cliente` |
| `nome`, `tipo_pessoa`, `uf`, `cidade`, `data_cadastro`, `ativo` | Mesmo nome |
| `possui_email` | `email IS NOT NULL` (a Silver anula o e-mail inválido) |
| `possui_documento` | `documento IS NOT NULL` |
| `documento_dv_invalido` | Mesmo nome (EDA-011) |

O e-mail e o documento ficam na Silver: são dados pessoais que nenhuma pergunta usa.

### `dim_product`

Origem: `silver.produtos`. É SCD tipo 1 e não tem o estoque, que é histórico e fica na `fact_inventory`.

| Coluna | Origem |
|---|---|
| `product_key`, `id_produto` | `id_produto` |
| `descricao`, `codigo_categoria`, `categoria`, `sku`, `data_cadastro`, `ativo` | Mesmo nome |
| `preco_atual`, `custo_atual` | `preco`, `custo` |

### `dim_canal` e `dim_pagamento`

Origem: os valores distintos de `silver.pedidos.canal` e de `silver.pedidos.forma_pagamento`, com uma descrição legível. A `dim_pagamento` tem ainda `parcelavel`, que só é verdadeiro para `CARTAO_CREDITO`.

### `fact_sales`

- **Origem:** `silver.itens_pedido` `INNER JOIN` `silver.pedidos` por `id_pedido`, só os pedidos com `status = 'PAGO'`. Um item cujo pedido não existe fica fora, porque sem pedido não há status.
- **Grão:** um item de pedido pago. `sale_key` é igual a `id_item`.
- **Partição:** `year` e `month` da data da venda. A data da venda é a `data_pagamento` do pedido ou, se ela for nula, a `data_pedido`.

| Coluna | Origem ou cálculo |
|---|---|
| `date_key` | Data da venda (acima) |
| `product_key` | `id_produto`; `-1` se `produto_inexistente` |
| `customer_key` | `pedidos.id_cliente`; `-1` se `cliente_inexistente` |
| `canal_key`, `pagamento_key` | Posição no domínio; `-1` se nulo |
| `id_pedido`, `sequencia`, `quantidade`, `valor_unitario`, `valor_total`, `valor_desconto` | Item |
| `desconto_rateado` | `pedidos.valor_desconto × valor_total / soma(valor_total dos itens do pedido)` |
| `frete_rateado` | `pedidos.valor_frete × valor_total / soma(valor_total dos itens do pedido)` |
| `receita_liquida` | `valor_total − valor_desconto − desconto_rateado` |
| `parcelas` | `pedidos.parcelas` |
| `calculo_inconsistente` | O item ou o pedido não fecha (veja abaixo) |
| `sem_pagamento`, `data_ambigua` | `pedidos` (EDA-001 e EDA-002) |

**Rateio (diferente da aula).** O rateio é feito em centavos, e o último item do pedido recebe a sobra do arredondamento. Assim, a soma do `desconto_rateado` e a do `frete_rateado` fecham com o cabeçalho do pedido.

- A aula divide o frete por `pedidos.valor_total`, que já inclui o frete e já desconta o desconto. Com isso, a soma não fecha.
- A aula também ignora o desconto do cabeçalho. Como o desconto do item é zero em 100% das linhas (EDA-014), a receita líquida da aula seria igual à bruta.

**`calculo_inconsistente`** fica verdadeiro quando uma destas diferenças passa de R$ 0,01:

- no item, entre `valor_total` e `quantidade × valor_unitario − valor_desconto`;
- no pedido, entre `valor_total` e `soma dos itens − valor_desconto + valor_frete`.

A aula exclui as linhas com quantidade negativa. A Silver do projeto já remove o item com quantidade zero (EDA-004) e não tem quantidade negativa.

### `fact_inventory`

- **Origem:** `silver.produtos` com `ativo = true`.
- **Grão:** um produto por data de snapshot. A data é a da extração no Bronze (`_bronze_ts`), não a da execução da Gold. Assim, rodar a Gold duas vezes não inventa um dia novo.
- **Carga APPEND:** um arquivo por dia de snapshot, `gold/fact_inventory/year=/month=/fact_inventory_AAAAMMDD.parquet`. Rodar de novo no mesmo dia substitui só aquele arquivo, e os dias anteriores nunca são apagados.

| Coluna | Origem ou cálculo |
|---|---|
| `inventory_key` | `date_key × 1.000.000 + id_produto` |
| `date_key` | Data do snapshot |
| `product_key` | `id_produto` |
| `estoque`, `custo_unitario`, `preco_unitario` | `estoque`, `custo`, `preco` |
| `valor_estoque` | `estoque × custo_unitario` |

## 3. Criação das tabelas

A aula cria as tabelas por `CREATE TABLE AS` (CTAS) ou pela Glue API dentro da Lambda. No projeto, o caminho é este:

1. **Catálogo:** as DDLs versionadas em [`sql/athena/gold/`](../sql/athena/gold/) criam o database `gold` e as sete tabelas externas, com *partition projection* nas duas tabelas fato. Elas rodam uma vez no Athena, como as DDLs da Silver. Um teste ([`test_athena_gold_ddl.py`](../tests/test_athena_gold_ddl.py)) garante que as DDLs seguem o contrato.
2. **Dados:** a Lambda `lambda_gold` grava o Parquet, uma tabela por invocação. As dimensões e a `fact_sales` são substituídas por inteiro (o arquivo novo é gravado antes de o antigo ser apagado). A `fact_inventory` é acrescentada.

   ```bash
   aws lambda invoke --function-name lambda_gold \
     --cli-binary-format raw-in-base64-out \
     --payload '{"table": "fact_sales"}' resposta.json
   ```

   A resposta traz `table`, `mode`, `rows_written`, `sources`, `s3_keys`, `deleted_keys`, `partitions` e `run_ts`. A métrica `RowsGold` vai para o CloudWatch.
3. **Views:** [`sql/athena/views/`](../sql/athena/views/), aplicadas com `uv run python scripts/athena_views.py`.

Ordem sugerida: as dimensões, depois as fatos. A Gold só depende da Silver; entre as tabelas da Gold não há dependência na gravação.

## 4. Perguntas de negócio

As consultas ficam em [`docs/queries/gold/`](queries/gold/). Elas rodam no Athena e, nos testes, no DuckDB sobre a Gold gerada pelos fixtures ([`test_athena.py`](../tests/test_athena.py)).

| # | Pergunta | Tabelas | Consulta |
|---|---|---|---|
| 1 | Qual o tamanho do negócio? | `fact_sales` | [`01_tamanho_do_negocio.sql`](queries/gold/01_tamanho_do_negocio.sql) |
| 2 | Como a receita evolui ao longo do tempo? | `fact_sales` × `dim_date` | [`02_receita_mensal.sql`](queries/gold/02_receita_mensal.sql) |
| 3 | Algum canal está crescendo ou caindo? | `fact_channel_performance` | [`03_canal_mes_a_mes.sql`](queries/gold/03_canal_mes_a_mes.sql) |
| 4 | Quais produtos geram mais receita? | `fact_product_performance` | [`04_top_produtos.sql`](queries/gold/04_top_produtos.sql) |
| 5 | Quais clientes geram mais receita? | `fact_sales` × `dim_customer` | [`05_top_clientes.sql`](queries/gold/05_top_clientes.sql) |
| 6 | Há sazonalidade? Quais meses e trimestres vendem mais? | `fact_sales` × `dim_date` | [`06_sazonalidade.sql`](queries/gold/06_sazonalidade.sql) |
| 7 | Fim de semana vende mais que dia útil? | `fact_sales` × `dim_date` | [`07_fim_de_semana_vs_dia_util.sql`](queries/gold/07_fim_de_semana_vs_dia_util.sql) |

Exemplo (pergunta 2):

```sql
SELECT d.year, d.month, d.month_name,
       count(DISTINCT f.id_pedido) AS pedidos,
       sum(f.receita_liquida) AS receita_liquida
FROM gold.fact_sales AS f
INNER JOIN gold.dim_date AS d ON f.date_key = d.date_key
GROUP BY d.year, d.month, d.month_name
ORDER BY d.year, d.month
```

### Views

- **`gold.fact_channel_performance`:** ano, mês e canal, com pedidos, itens, clientes únicos, receita bruta, desconto total, receita líquida, frete, ticket médio por pedido e percentual de desconto.
- **`gold.fact_product_performance`:** ano, mês e produto, com pedidos, itens, receita bruta, desconto total, receita líquida, frete, ticket médio por item e margem bruta. A margem usa o custo atual da `dim_product`, então é uma aproximação. O custo de cada dia está na `fact_inventory` a partir do primeiro snapshot.

## 5. Limites conhecidos

- **Canais:** o curso tem seis canais e a Silver aceita dois (`WEBSITE` e `APP_MOBILE`). Se o ERP passar a mandar outro, a Silver o anula e a Gold o leva para o `-1`. Para entrar na dimensão, o valor precisa ser adicionado ao domínio da Silver e ao `transform.CANAIS`, no fim da lista ([`curso-vs-projeto.md`](curso-vs-projeto.md)).
- **Volume:** a Lambda lê a Silver inteira das fontes de cada tabela. Com o volume atual (kB), isso é irrelevante. Com volume grande, a `fact_sales` pode passar a regravar só as partições afetadas, como a Silver faz.
- **Custo histórico:** o ERP guarda só o custo atual. A margem por venda antiga é aproximada até haver snapshots suficientes na `fact_inventory`.
