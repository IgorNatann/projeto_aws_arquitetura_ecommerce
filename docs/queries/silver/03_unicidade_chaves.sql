-- Unicidade da chave de cada tabela da Silver. Esperado: duplicados = 0 em todas as linhas.
-- itens_pedido aparece duas vezes: pela chave da Silver (id_item) e pela chave de negocio
-- (id_pedido, sequencia).
SELECT 'clientes' AS tabela, 'id_cliente' AS chave,
       COUNT(*) AS total_linhas,
       COUNT(DISTINCT id_cliente) AS total_unicos,
       COUNT(*) - COUNT(DISTINCT id_cliente) AS duplicados
FROM silver.clientes
UNION ALL
SELECT 'produtos', 'id_produto',
       COUNT(*), COUNT(DISTINCT id_produto), COUNT(*) - COUNT(DISTINCT id_produto)
FROM silver.produtos
UNION ALL
SELECT 'pagamentos', 'id_pagamento',
       COUNT(*), COUNT(DISTINCT id_pagamento), COUNT(*) - COUNT(DISTINCT id_pagamento)
FROM silver.pagamentos
UNION ALL
SELECT 'pedidos', 'id_pedido',
       COUNT(*), COUNT(DISTINCT id_pedido), COUNT(*) - COUNT(DISTINCT id_pedido)
FROM silver.pedidos
UNION ALL
SELECT 'itens_pedido', 'id_item',
       COUNT(*), COUNT(DISTINCT id_item), COUNT(*) - COUNT(DISTINCT id_item)
FROM silver.itens_pedido
UNION ALL
SELECT 'itens_pedido', 'id_pedido|sequencia',
       COUNT(*),
       COUNT(DISTINCT CONCAT(CAST(id_pedido AS VARCHAR), '|', CAST(sequencia AS VARCHAR))),
       COUNT(*) - COUNT(DISTINCT CONCAT(CAST(id_pedido AS VARCHAR), '|', CAST(sequencia AS VARCHAR)))
FROM silver.itens_pedido
ORDER BY tabela, chave;
