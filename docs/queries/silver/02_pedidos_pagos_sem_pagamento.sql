-- Pedidos com status PAGO sem nenhuma linha em pagamentos.
-- Esperado: nao vazio. E um achado conhecido da origem (EDA-001, EDA-012), sinalizado
-- na coluna sem_pagamento; em 08/12/2026 eram 7 pedidos PAGO entre os 11 sem pagamento.
SELECT
    p.id_pedido,
    p.status,
    p.sem_pagamento,
    count(pg.id_pedido) AS qtd_pagamentos
FROM silver.pedidos p
LEFT JOIN silver.pagamentos pg
    ON p.id_pedido = pg.id_pedido
WHERE p.status = 'PAGO'
GROUP BY p.id_pedido, p.status, p.sem_pagamento
HAVING count(pg.id_pedido) = 0
ORDER BY p.id_pedido;
