-- Pergunta 5: quais clientes geram mais receita? Os 10 maiores no periodo todo.
SELECT
    c.customer_key,
    c.nome,
    c.tipo_pessoa,
    c.uf,
    count(DISTINCT f.id_pedido) AS pedidos,
    sum(f.receita_liquida) AS receita_liquida
FROM gold.fact_sales AS f
INNER JOIN gold.dim_customer AS c ON f.customer_key = c.customer_key
GROUP BY c.customer_key, c.nome, c.tipo_pessoa, c.uf
ORDER BY receita_liquida DESC
LIMIT 10
