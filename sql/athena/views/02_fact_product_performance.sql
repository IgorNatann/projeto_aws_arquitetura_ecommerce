-- Desempenho por produto e mes (pergunta 4 do docs/gold_model.md), sobre a fact_sales (so pedidos PAGO).
-- margem_bruta usa o custo atual da dim_product (SCD tipo 1): e uma aproximacao, o custo da epoca
-- da venda esta na fact_inventory a partir do primeiro snapshot.
CREATE OR REPLACE VIEW gold.fact_product_performance AS
SELECT
    d.year,
    d.month,
    p.product_key,
    p.id_produto,
    p.descricao,
    p.codigo_categoria,
    p.categoria,
    count(DISTINCT f.id_pedido) AS pedidos,
    sum(f.quantidade) AS itens_vendidos,
    sum(f.valor_total) AS receita_bruta,
    sum(f.valor_desconto + f.desconto_rateado) AS desconto_total,
    sum(f.receita_liquida) AS receita_liquida,
    sum(f.frete_rateado) AS frete_rateado,
    round(sum(f.receita_liquida) / nullif(sum(f.quantidade), 0), 2) AS ticket_medio_item,
    sum(f.receita_liquida - f.quantidade * p.custo_atual) AS margem_bruta
FROM gold.fact_sales AS f
INNER JOIN gold.dim_product AS p ON f.product_key = p.product_key
INNER JOIN gold.dim_date AS d ON f.date_key = d.date_key
GROUP BY
    d.year, d.month, p.product_key, p.id_produto, p.descricao, p.codigo_categoria, p.categoria
