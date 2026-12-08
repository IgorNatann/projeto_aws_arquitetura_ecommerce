SELECT 'erp_hp_clie' AS tbl,'cod_clie' AS col, count_if(cod_clie <> '' AND try_cast(cod_clie AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(cod_clie AS BIGINT) < 0) AS negativos, count_if(try_cast(cod_clie AS BIGINT) = 0) AS zeros FROM erp_hp_clie
UNION ALL
SELECT 'erp_it_prod' AS tbl,'cod_prod' AS col, count_if(cod_prod <> '' AND try_cast(cod_prod AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(cod_prod AS BIGINT) < 0) AS negativos, count_if(try_cast(cod_prod AS BIGINT) = 0) AS zeros FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl,'vl_preco' AS col, count_if(vl_preco <> '' AND try_cast(vl_preco AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_preco AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_preco AS DECIMAL(14,2)) = 0) AS zeros FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl,'vl_custo' AS col, count_if(vl_custo <> '' AND try_cast(vl_custo AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_custo AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_custo AS DECIMAL(14,2)) = 0) AS zeros FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl,'qt_estq' AS col, count_if(qt_estq <> '' AND try_cast(qt_estq AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(qt_estq AS BIGINT) < 0) AS negativos, count_if(try_cast(qt_estq AS BIGINT) = 0) AS zeros FROM erp_it_prod
UNION ALL
SELECT 'erp_ov_cabe' AS tbl,'nr_ov' AS col, count_if(nr_ov <> '' AND try_cast(nr_ov AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(nr_ov AS BIGINT) < 0) AS negativos, count_if(try_cast(nr_ov AS BIGINT) = 0) AS zeros FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl,'cod_clie' AS col, count_if(cod_clie <> '' AND try_cast(cod_clie AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(cod_clie AS BIGINT) < 0) AS negativos, count_if(try_cast(cod_clie AS BIGINT) = 0) AS zeros FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl,'vl_tot' AS col, count_if(vl_tot <> '' AND try_cast(vl_tot AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_tot AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_tot AS DECIMAL(14,2)) = 0) AS zeros FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl,'vl_desc' AS col, count_if(vl_desc <> '' AND try_cast(vl_desc AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_desc AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_desc AS DECIMAL(14,2)) = 0) AS zeros FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl,'vl_frete' AS col, count_if(vl_frete <> '' AND try_cast(vl_frete AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_frete AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_frete AS DECIMAL(14,2)) = 0) AS zeros FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl,'nr_parcelas' AS col, count_if(nr_parcelas <> '' AND try_cast(nr_parcelas AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(nr_parcelas AS BIGINT) < 0) AS negativos, count_if(try_cast(nr_parcelas AS BIGINT) = 0) AS zeros FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_item' AS tbl,'id_item' AS col, count_if(id_item <> '' AND try_cast(id_item AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(id_item AS BIGINT) < 0) AS negativos, count_if(try_cast(id_item AS BIGINT) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'nr_ov' AS col, count_if(nr_ov <> '' AND try_cast(nr_ov AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(nr_ov AS BIGINT) < 0) AS negativos, count_if(try_cast(nr_ov AS BIGINT) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'cod_prod' AS col, count_if(cod_prod <> '' AND try_cast(cod_prod AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(cod_prod AS BIGINT) < 0) AS negativos, count_if(try_cast(cod_prod AS BIGINT) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'qt_item' AS col, count_if(qt_item <> '' AND try_cast(qt_item AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(qt_item AS BIGINT) < 0) AS negativos, count_if(try_cast(qt_item AS BIGINT) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'vl_unit' AS col, count_if(vl_unit <> '' AND try_cast(vl_unit AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_unit AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_unit AS DECIMAL(14,2)) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'vl_tot_item' AS col, count_if(vl_tot_item <> '' AND try_cast(vl_tot_item AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_tot_item AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_tot_item AS DECIMAL(14,2)) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'vl_desc_item' AS col, count_if(vl_desc_item <> '' AND try_cast(vl_desc_item AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_desc_item AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_desc_item AS DECIMAL(14,2)) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl,'nr_seq' AS col, count_if(nr_seq <> '' AND try_cast(nr_seq AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(nr_seq AS BIGINT) < 0) AS negativos, count_if(try_cast(nr_seq AS BIGINT) = 0) AS zeros FROM erp_ov_item
UNION ALL
SELECT 'erp_fn_pgto' AS tbl,'id_pgto' AS col, count_if(id_pgto <> '' AND try_cast(id_pgto AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(id_pgto AS BIGINT) < 0) AS negativos, count_if(try_cast(id_pgto AS BIGINT) = 0) AS zeros FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl,'nr_ov' AS col, count_if(nr_ov <> '' AND try_cast(nr_ov AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(nr_ov AS BIGINT) < 0) AS negativos, count_if(try_cast(nr_ov AS BIGINT) = 0) AS zeros FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl,'vl_pgto' AS col, count_if(vl_pgto <> '' AND try_cast(vl_pgto AS DECIMAL(14,2)) IS NULL) AS nao_converte, count_if(try_cast(vl_pgto AS DECIMAL(14,2)) < 0) AS negativos, count_if(try_cast(vl_pgto AS DECIMAL(14,2)) = 0) AS zeros FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl,'nr_parcela' AS col, count_if(nr_parcela <> '' AND try_cast(nr_parcela AS BIGINT) IS NULL) AS nao_converte, count_if(try_cast(nr_parcela AS BIGINT) < 0) AS negativos, count_if(try_cast(nr_parcela AS BIGINT) = 0) AS zeros FROM erp_fn_pgto
