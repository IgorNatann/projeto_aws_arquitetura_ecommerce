SELECT 'sem pgto por status' AS chk, c.cd_status AS a, cast(count(*) AS VARCHAR) AS b, '' AS c FROM erp_ov_cabe c LEFT JOIN (SELECT DISTINCT nr_ov FROM erp_fn_pgto) g ON c.nr_ov=g.nr_ov WHERE g.nr_ov IS NULL GROUP BY 2
UNION ALL SELECT 'item sem produto: qt/vl_unit', qt_item, vl_unit, vl_tot_item FROM erp_ov_item WHERE cod_prod=''
UNION ALL SELECT 'desc>tot', nr_ov, vl_tot, vl_desc FROM erp_ov_cabe WHERE cast(vl_desc AS DECIMAL(14,2))>cast(vl_tot AS DECIMAL(14,2))
UNION ALL SELECT 'pgto<>tot', c.nr_ov, c.vl_tot, cast(sum(cast(g.vl_pgto AS DECIMAL(14,2))) AS VARCHAR) FROM erp_ov_cabe c JOIN erp_fn_pgto g ON c.nr_ov=g.nr_ov GROUP BY c.nr_ov, c.vl_tot HAVING abs(cast(c.vl_tot AS DECIMAL(14,2))-sum(cast(g.vl_pgto AS DECIMAL(14,2))))>0.05
UNION ALL SELECT 'devolvido sem estorno', c.nr_ov, c.cd_status, '' FROM erp_ov_cabe c WHERE c.cd_status='DEVOLVIDO' AND c.nr_ov NOT IN (SELECT nr_ov FROM erp_fn_pgto WHERE cd_status_pgto='ESTORNADO')
UNION ALL SELECT 'categ por cd_categ', cd_categ, array_join(array_agg(DISTINCT ds_categ),' / '), '' FROM erp_it_prod GROUP BY cd_categ
UNION ALL SELECT 'cabe: soma itens vs vl_tot (diferenca = frete-desc?) amostra', nr_ov, '', '' FROM erp_ov_cabe WHERE FALSE
UNION ALL SELECT 'pgto duplicado (nr_ov,cod_prod) amostra', nr_ov, cod_prod, cast(count(*) AS VARCHAR) FROM erp_ov_item WHERE cod_prod<>'' GROUP BY nr_ov, cod_prod HAVING count(*)>1 AND nr_ov IN ('100','101','102','103','104','105','106','107','108','109')
UNION ALL SELECT 'itens por (nr_ov,cod_prod) repetidos: total linhas extras', '', cast(sum(n-1) AS VARCHAR), '' FROM (SELECT count(*) n FROM erp_ov_item WHERE cod_prod<>'' GROUP BY nr_ov,cod_prod HAVING count(*)>1)
