-- Unicidade da chave de cada tabela da Silver. Esperado: duplicados = 0 em todas as linhas.
-- itens_pedido aparece duas vezes: pela chave da Silver (id_item) e pela chave de negocio
-- (id_pedido, sequencia).
SELECT 'clientes' AS tabela, 'id_cliente' AS chave,
       count(*) AS total_linhas,
       count(DISTINCT id_cliente) AS total_unicos,
       count(*) - count(DISTINCT id_cliente) AS duplicados
FROM silver.clientes
UNION ALL
SELECT 'produtos', 'id_produto',
       count(*), count(DISTINCT id_produto), count(*) - count(DISTINCT id_produto)
FROM silver.produtos
UNION ALL
SELECT 'pagamentos', 'id_pagamento',
       count(*), count(DISTINCT id_pagamento), count(*) - count(DISTINCT id_pagamento)
FROM silver.pagamentos
UNION ALL
SELECT 'pedidos', 'id_pedido',
       count(*), count(DISTINCT id_pedido), count(*) - count(DISTINCT id_pedido)
FROM silver.pedidos
UNION ALL
SELECT 'itens_pedido', 'id_item',
       count(*), count(DISTINCT id_item), count(*) - count(DISTINCT id_item)
FROM silver.itens_pedido
UNION ALL
SELECT 'itens_pedido', 'id_pedido|sequencia',
       count(*),
       count(DISTINCT concat(cast(id_pedido AS VARCHAR), '|', cast(sequencia AS VARCHAR))),
       count(*) - count(DISTINCT concat(cast(id_pedido AS VARCHAR), '|', cast(sequencia AS VARCHAR)))
FROM silver.itens_pedido
ORDER BY tabela, chave;
