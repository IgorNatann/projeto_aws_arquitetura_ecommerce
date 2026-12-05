-- Participacao de cada forma de pagamento na receita, por trimestre.
SELECT
    t.ano,
    t.trimestre,
    f.forma_pagamento,
    sum(f.valor_total) AS receita,
    round(
        100.0 * sum(f.valor_total)
        / sum(sum(f.valor_total)) OVER (PARTITION BY t.ano, t.trimestre),
        1
    ) AS percentual
FROM fato_pedidos AS f
INNER JOIN dim_tempo AS t ON f.data_key = t.data_key
WHERE f.status = 'PAGO'
GROUP BY t.ano, t.trimestre, f.forma_pagamento
ORDER BY t.ano, t.trimestre, receita DESC
