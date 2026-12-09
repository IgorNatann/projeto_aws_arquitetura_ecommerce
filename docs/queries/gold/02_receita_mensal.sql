-- Pergunta 2: como a receita evolui ao longo do tempo? Receita liquida por mes.
SELECT
    d.year,
    d.month,
    d.month_name,
    count(DISTINCT f.id_pedido) AS pedidos,
    sum(f.receita_liquida) AS receita_liquida
FROM gold.fact_sales AS f
INNER JOIN gold.dim_date AS d ON f.date_key = d.date_key
GROUP BY d.year, d.month, d.month_name
ORDER BY d.year, d.month
