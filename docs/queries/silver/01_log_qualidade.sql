-- Resumo do log de qualidade: o que a Silver removeu ou anulou na última execução, por tabela, etapa e campo.
-- O log é acumulativo: cada execução registra de novo o que encontrar no snapshot da Bronze, que é completo.
-- Para o histórico, tire o WHERE e agrupe também por run_timestamp.
-- Para ver as linhas originais: SELECT * FROM silver.data_quality_log WHERE table_name = 'itens_pedido'
SELECT
    table_name,
    validation_step,
    field_name,
    action_taken,
    count(*) AS linhas
FROM silver.data_quality_log
WHERE run_timestamp = (SELECT max(run_timestamp) FROM silver.data_quality_log)
GROUP BY table_name, validation_step, field_name, action_taken
ORDER BY table_name, linhas DESC;
