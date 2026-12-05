-- Os 10 produtos com maior receita em pedidos pagos.
SELECT
    p.descricao,
    p.categoria,
    sum(i.quantidade) AS unidades,
    sum(i.valor_total) AS receita,
    sum(i.margem_bruta) AS margem_bruta
FROM fato_itens_pedido AS i
INNER JOIN dim_produto AS p ON i.id_produto = p.id_produto
WHERE i.status_pedido = 'PAGO'
GROUP BY p.descricao, p.categoria
ORDER BY receita DESC
LIMIT 10
