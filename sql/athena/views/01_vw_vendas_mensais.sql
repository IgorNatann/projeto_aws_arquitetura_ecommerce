-- Vendas pagas por mes e canal.
CREATE OR REPLACE VIEW vw_vendas_mensais AS
SELECT
    t.ano_mes,
    f.canal,
    count(*) AS pedidos,
    sum(f.qtd_unidades) AS unidades,
    sum(f.valor_total) AS receita,
    round(avg(f.valor_total), 2) AS ticket_medio
FROM fato_pedidos AS f
INNER JOIN dim_tempo AS t ON f.data_key = t.data_key
WHERE f.status = 'PAGO'
GROUP BY t.ano_mes, f.canal
