SELECT 'erp_hp_clie.tp_pessoa' AS col, tp_pessoa AS valor, count(*) AS n FROM erp_hp_clie GROUP BY 2
UNION ALL
SELECT 'erp_hp_clie.cd_uf' AS col, cd_uf AS valor, count(*) AS n FROM erp_hp_clie GROUP BY 2
UNION ALL
SELECT 'erp_hp_clie.st_ativo' AS col, st_ativo AS valor, count(*) AS n FROM erp_hp_clie GROUP BY 2
UNION ALL
SELECT 'erp_it_prod.cd_categ' AS col, cd_categ AS valor, count(*) AS n FROM erp_it_prod GROUP BY 2
UNION ALL
SELECT 'erp_it_prod.ds_categ' AS col, ds_categ AS valor, count(*) AS n FROM erp_it_prod GROUP BY 2
UNION ALL
SELECT 'erp_ov_cabe.cd_status' AS col, cd_status AS valor, count(*) AS n FROM erp_ov_cabe GROUP BY 2
UNION ALL
SELECT 'erp_ov_cabe.cd_canal' AS col, cd_canal AS valor, count(*) AS n FROM erp_ov_cabe GROUP BY 2
UNION ALL
SELECT 'erp_ov_cabe.cd_pgto' AS col, cd_pgto AS valor, count(*) AS n FROM erp_ov_cabe GROUP BY 2
UNION ALL
SELECT 'erp_fn_pgto.cd_pgto' AS col, cd_pgto AS valor, count(*) AS n FROM erp_fn_pgto GROUP BY 2
UNION ALL
SELECT 'erp_fn_pgto.cd_status_pgto' AS col, cd_status_pgto AS valor, count(*) AS n FROM erp_fn_pgto GROUP BY 2
ORDER BY 1, 3 DESC
