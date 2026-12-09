-- Pergunta 4: quais produtos geram mais receita? Os 10 maiores no periodo todo.
SELECT
    descricao,
    categoria,
    sum(itens_vendidos) AS itens_vendidos,
    sum(receita_liquida) AS receita_liquida,
    sum(margem_bruta) AS margem_bruta
FROM gold.fact_product_performance
GROUP BY product_key, descricao, categoria
ORDER BY receita_liquida DESC
LIMIT 10
