-- Pergunta 6: ha sazonalidade? Receita por trimestre e mes do ano, somando todos os anos.
SELECT
    d.quarter,
    d.month,
    d.month_name,
    count(DISTINCT d.year) AS anos_com_venda,
    sum(f.receita_liquida) AS receita_liquida
FROM gold.fact_sales AS f
INNER JOIN gold.dim_date AS d ON f.date_key = d.date_key
GROUP BY d.quarter, d.month, d.month_name
ORDER BY d.quarter, d.month
