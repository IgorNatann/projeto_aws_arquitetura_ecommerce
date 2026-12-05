-- Receita, custo e margem bruta por mes e categoria (pedidos pagos).
CREATE OR REPLACE VIEW vw_receita_por_categoria AS
SELECT
    t.ano_mes,
    p.categoria,
    sum(i.quantidade) AS unidades,
    sum(i.valor_total - i.valor_desconto) AS receita,
    sum(i.custo_total) AS custo,
    sum(i.margem_bruta) AS margem_bruta
FROM fato_itens_pedido AS i
INNER JOIN dim_produto AS p ON i.id_produto = p.id_produto
INNER JOIN dim_tempo AS t ON i.data_key = t.data_key
WHERE i.status_pedido = 'PAGO'
GROUP BY t.ano_mes, p.categoria
