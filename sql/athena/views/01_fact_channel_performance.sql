-- Desempenho por canal e mes (pergunta 3 do docs/gold_model.md), sobre a fact_sales (so pedidos PAGO).
-- desconto_total soma o desconto do item e o desconto do pedido rateado; receita_liquida ja desconta os dois.
CREATE OR REPLACE VIEW gold.fact_channel_performance AS
SELECT
    d.year,
    d.month,
    c.canal_key,
    c.canal,
    c.nome_canal,
    count(DISTINCT f.id_pedido) AS pedidos,
    sum(f.quantidade) AS itens_vendidos,
    count(DISTINCT f.customer_key) AS clientes_unicos,
    sum(f.valor_total) AS receita_bruta,
    sum(f.valor_desconto + f.desconto_rateado) AS desconto_total,
    sum(f.receita_liquida) AS receita_liquida,
    sum(f.frete_rateado) AS frete_rateado,
    round(sum(f.receita_liquida) / count(DISTINCT f.id_pedido), 2) AS ticket_medio_pedido,
    round(
        100 * cast(sum(f.valor_desconto + f.desconto_rateado) AS DOUBLE)
        / nullif(cast(sum(f.valor_total) AS DOUBLE), 0),
        2
    ) AS pct_desconto
FROM gold.fact_sales AS f
INNER JOIN gold.dim_canal AS c ON f.canal_key = c.canal_key
INNER JOIN gold.dim_date AS d ON f.date_key = d.date_key
GROUP BY d.year, d.month, c.canal_key, c.canal, c.nome_canal
