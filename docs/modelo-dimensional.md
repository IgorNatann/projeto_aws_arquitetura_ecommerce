# Modelo dimensional (Gold)

> **Histórico.** Este é o desenho da Gold antiga (Terraform), substituída pela Gold do [ADR 0012](adr/0012-gold-star-schema-em-lambda.md). O modelo atual está em [`gold_model.md`](gold_model.md); o código e os testes citados abaixo foram removidos.

A Lambda Gold (`src/pipeline/gold.py`) monta um star schema a partir da Silver. O schema de cada tabela está em [`src/pipeline/contracts/gold.json`](../src/pipeline/contracts/gold.json), que também deve servir de base para as tabelas do Glue.

```
                 dim_tempo (data_key)
                    │
dim_cliente ── fato_pedidos ──┐
   │  │              │        │ id_pedido (dimensão degenerada)
   │  └──── fato_itens_pedido ── dim_produto
   │                 │
   └──────── fato_pagamentos
```

## Tabelas

| Tabela | Grão | Chaves | Medidas |
|---|---|---|---|
| `fato_pedidos` | Um pedido | `id_cliente`, `data_key` | itens, unidades, valor dos itens, desconto, frete, total, valor pago |
| `fato_itens_pedido` | Um item de pedido | `id_produto`, `id_cliente`, `data_key` | quantidade, valor unitário, receita, desconto, custo, margem bruta |
| `fato_pagamentos` | Uma parcela | `id_cliente`, `data_key` (do pagamento) | valor |
| `dim_cliente` | Um cliente | `id_cliente` | — |
| `dim_produto` | Um produto | `id_produto` | — |
| `dim_tempo` | Um dia | `data_key` (`AAAAMMDD`) | — |

## Decisões

- **Chaves naturais do ERP** nas dimensões (`id_cliente`, `id_produto`). As dimensões são SCD tipo 1 (estado atual), então uma chave substituta não acrescenta nada; histórico (SCD 2) exigiria `updated_at` na origem ([ADR 0005](adr/0005-extracao-incremental-e-layout-do-bronze.md)).
- **`dim_tempo`** cobre anos completos, do primeiro ao último ano com pedidos ou pagamentos, para que filtros por mês ou trimestre não percam dias sem venda.
- **Custo e margem são aproximações:** o ERP só guarda o custo atual do produto, então `custo_total` = quantidade × custo atual.
- **Integridade:** itens sem produto saem na Silver (registrados no log de qualidade); linhas órfãs chegam marcadas com flags (`cliente_inexistente`, `pedido_inexistente`, `produto_inexistente`), e a Gold só aceita fatos com dimensões válidas ([Data Quality](data-quality.md)).
- **Reconstrução completa:** a Gold é regravada inteira a cada execução, um Parquet por tabela. Com milhares de linhas é mais simples e sempre consistente com a Silver. Se o volume crescer, os fatos podem ser particionados por `ano_mes` sem mudar as colunas.

## Conferências automatizadas

O teste de integração (`tests/test_gold.py`) roda o pipeline inteiro contra o OLTP do Docker e verifica: 500 pedidos, 731 dias no calendário (2023 e 2024), toda chave estrangeira presente na dimensão, soma dos itens igual ao `valor_itens` dos pedidos e `valor_total = itens - desconto + frete` em todos os pedidos.
