-- Pergunta 1: qual o tamanho do negocio? Totais das vendas pagas.
SELECT
    count(DISTINCT id_pedido) AS pedidos,
    sum(quantidade) AS itens_vendidos,
    count(DISTINCT customer_key) AS clientes,
    sum(valor_total) AS receita_bruta,
    sum(receita_liquida) AS receita_liquida,
    round(sum(receita_liquida) / count(DISTINCT id_pedido), 2) AS ticket_medio_pedido
FROM gold.fact_sales
