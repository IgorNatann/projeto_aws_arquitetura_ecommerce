-- Pedidos pagos cujo valor aprovado difere do total (arredondamento das parcelas
-- ou pedido sem pagamento): insumo para a conciliacao financeira.
SELECT
    id_pedido,
    forma_pagamento,
    parcelas,
    valor_total,
    valor_pago,
    valor_pago - valor_total AS diferenca,
    possui_pagamento
FROM fato_pedidos
WHERE status = 'PAGO' AND valor_pago <> valor_total
ORDER BY abs(valor_pago - valor_total) DESC
