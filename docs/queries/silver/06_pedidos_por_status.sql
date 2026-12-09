-- Distribuicao dos pedidos por status. Esperado: so PAGO, CANCELADO, PENDENTE e DEVOLVIDO;
-- uma linha com status nulo indica valor fora do dominio (anulado e registrado no log).
SELECT
    status,
    count(*) AS qtd
FROM silver.pedidos
GROUP BY status
ORDER BY qtd DESC;
