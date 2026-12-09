-- Resumo do log de qualidade: o que a Silver removeu ou anulou, por tabela, etapa e campo.
-- Para ver as linhas originais, troque por: SELECT * FROM silver.data_quality_log WHERE table_name = 'itens_pedido'
SELECT
    table_name,
    validation_step,
    field_name,
    action_taken,
    COUNT(*) AS linhas
FROM silver.data_quality_log
GROUP BY table_name, validation_step, field_name, action_taken
ORDER BY table_name, linhas DESC;
