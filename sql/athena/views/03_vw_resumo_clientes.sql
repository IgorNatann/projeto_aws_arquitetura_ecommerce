-- Resumo por cliente: frequencia, valor e recencia (base para RFM).
CREATE OR REPLACE VIEW vw_resumo_clientes AS
SELECT
    c.id_cliente,
    c.nome,
    c.tipo_pessoa,
    c.uf,
    count(f.id_pedido) AS pedidos,
    coalesce(sum(f.valor_total), 0) AS receita,
    min(f.data_pedido) AS primeiro_pedido,
    max(f.data_pedido) AS ultimo_pedido
FROM dim_cliente AS c
LEFT JOIN fato_pedidos AS f ON c.id_cliente = f.id_cliente AND f.status = 'PAGO'
GROUP BY c.id_cliente, c.nome, c.tipo_pessoa, c.uf
