-- OLTP (RDS PostgreSQL) - Passo 6: executa a geracao de pedidos, itens e pagamentos.
-- Depende de 03_seed_clientes.sql, 04_seed_produtos.sql e 05_fn_gerar_dados_pedidos.sql.
-- Atencao: carga nao idempotente; cada execucao adiciona 500 pedidos.
SET search_path TO rds_erp_ecommerce;

SELECT gerar_dados_pedidos();
