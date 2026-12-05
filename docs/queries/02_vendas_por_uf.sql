-- Pedidos, receita e ticket medio por estado e tipo de pessoa.
SELECT
    c.uf,
    c.tipo_pessoa,
    count(*) AS pedidos,
    sum(f.valor_total) AS receita,
    round(avg(f.valor_total), 2) AS ticket_medio
FROM fato_pedidos AS f
INNER JOIN dim_cliente AS c ON f.id_cliente = c.id_cliente
WHERE f.status = 'PAGO'
GROUP BY c.uf, c.tipo_pessoa
ORDER BY receita DESC
