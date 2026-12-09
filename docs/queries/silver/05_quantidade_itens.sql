-- Itens com quantidade zero ou negativa. Esperado: 0 e 0, porque a Silver remove o item com
-- quantidade <= 0 (EDA-004) e registra a remocao no data_quality_log (validity_filter).
-- Diferente do curso, que aceita a quantidade negativa e so a sinaliza.
SELECT
    SUM(CASE WHEN quantidade = 0 THEN 1 ELSE 0 END) AS qt_zero,
    SUM(CASE WHEN quantidade < 0 THEN 1 ELSE 0 END) AS qt_negativa
FROM silver.itens_pedido;
