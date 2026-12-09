-- Pergunta 3: algum canal esta crescendo ou caindo? Variacao da receita sobre o mes anterior.
SELECT
    canal,
    year,
    month,
    receita_liquida,
    round(
        100 * (
            cast(receita_liquida AS DOUBLE)
            / nullif(cast(lag(receita_liquida) OVER (PARTITION BY canal ORDER BY year, month) AS DOUBLE), 0)
            - 1
        ),
        2
    ) AS pct_variacao_mes_anterior
FROM gold.fact_channel_performance
ORDER BY canal, year, month
