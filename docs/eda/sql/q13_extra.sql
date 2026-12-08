WITH dn AS (SELECT nr_ov, CASE WHEN regexp_like(dt_ov,'^\d{4}-') THEN try(date_parse(dt_ov,'%Y-%m-%d')) WHEN try(cast(substr(dt_ov,4,2) AS INT))>12 THEN try(date_parse(dt_ov,'%m/%d/%Y')) ELSE try(date_parse(dt_ov,'%d/%m/%Y')) END d, cod_clie FROM erp_ov_cabe),
cn AS (SELECT cod_clie, CASE WHEN regexp_like(dt_cad,'^\d{4}-') THEN try(date_parse(dt_cad,'%Y-%m-%d')) WHEN regexp_like(dt_cad,'^\d{2}-\d{2}-\d{4}$') THEN try(date_parse(dt_cad,'%d-%m-%Y')) WHEN try(cast(substr(dt_cad,4,2) AS INT))>12 THEN try(date_parse(dt_cad,'%m/%d/%Y')) ELSE try(date_parse(dt_cad,'%d/%m/%Y')) END d FROM erp_hp_clie)
SELECT 'pedido anterior ao cadastro do cliente' AS chk, '' AS a, cast(count(*) AS VARCHAR) AS n FROM dn JOIN cn ON dn.cod_clie=cn.cod_clie WHERE dn.d<cn.d
UNION ALL SELECT 'cabe.dt_pgto vazia por status', cd_status, cast(count(*) AS VARCHAR) FROM erp_ov_cabe WHERE dt_pgto='' GROUP BY cd_status
UNION ALL SELECT 'cabe.dt_pgto preenchida por status', cd_status, cast(count(*) AS VARCHAR) FROM erp_ov_cabe WHERE dt_pgto<>'' GROUP BY cd_status
UNION ALL SELECT 'pgto.dt_pgto vazia por status_pgto', cd_status_pgto, cast(count(*) AS VARCHAR) FROM erp_fn_pgto WHERE dt_pgto='' GROUP BY cd_status_pgto
UNION ALL SELECT 'pgto nr_parcela>1 fora de cartao credito', cd_pgto, cast(count(*) AS VARCHAR) FROM erp_fn_pgto WHERE cast(nr_parcela AS INT)>1 AND upper(replace(cd_pgto,' ','_'))<>'CARTAO_CREDITO' GROUP BY cd_pgto
UNION ALL SELECT 'clie: dt_cad formato nao ISO', nm_clie_masc, cast(1 AS VARCHAR) FROM (SELECT cod_clie AS nm_clie_masc FROM erp_hp_clie WHERE NOT regexp_like(dt_cad,'^\d{4}-'))
