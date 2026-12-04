-- OLTP (RDS PostgreSQL) - Verificacao: contagem de registros por tabela.
-- Esperado apos uma carga completa: 49 clientes, 30 produtos, 500 pedidos,
-- ~1500 itens (inclui 5 itens sem produto) e pagamentos (um por parcela).
SET search_path TO rds_erp_ecommerce;

SELECT 'Clientes' AS tabela, count(*) AS registros FROM erp_hp_clie
UNION ALL
SELECT 'Produtos', count(*) FROM erp_it_prod
UNION ALL
SELECT 'Pedidos', count(*) FROM erp_ov_cabe
UNION ALL
SELECT 'Itens', count(*) FROM erp_ov_item
UNION ALL
SELECT 'Pagamentos', count(*) FROM erp_fn_pgto;
