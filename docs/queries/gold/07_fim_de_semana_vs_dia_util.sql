-- Pergunta 7: vende-se mais no fim de semana ou em dia util? Media diaria, para comparar grupos de tamanho diferente.
SELECT
    CASE
        WHEN d.is_weekend THEN 'fim de semana'
        WHEN d.is_holiday THEN 'feriado'
        ELSE 'dia util'
    END AS tipo_de_dia,
    count(DISTINCT d.date_key) AS dias_com_venda,
    sum(f.receita_liquida) AS receita_liquida,
    round(sum(f.receita_liquida) / count(DISTINCT d.date_key), 2) AS receita_media_por_dia
FROM gold.fact_sales AS f
INNER JOIN gold.dim_date AS d ON f.date_key = d.date_key
GROUP BY 1
ORDER BY receita_media_por_dia DESC
