SELECT 'hp_clie' AS t, count(*) AS n, count(DISTINCT "$path") AS f FROM erp_hp_clie
UNION ALL SELECT 'it_prod', count(*), count(DISTINCT "$path") FROM erp_it_prod
UNION ALL SELECT 'ov_cabe', count(*), count(DISTINCT "$path") FROM erp_ov_cabe
UNION ALL SELECT 'ov_item', count(*), count(DISTINCT "$path") FROM erp_ov_item
UNION ALL SELECT 'fn_pgto', count(*), count(DISTINCT "$path") FROM erp_fn_pgto
