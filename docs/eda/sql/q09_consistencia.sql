WITH it AS (SELECT nr_ov, cod_prod, cast(qt_item AS BIGINT) q, cast(vl_unit AS DECIMAL(14,2)) u, cast(vl_tot_item AS DECIMAL(14,2)) t, cast(vl_desc_item AS DECIMAL(14,2)) d FROM erp_ov_item),
cb AS (SELECT nr_ov, cd_pgto, cd_status, cast(vl_tot AS DECIMAL(14,2)) tot, cast(vl_desc AS DECIMAL(14,2)) dsc, cast(vl_frete AS DECIMAL(14,2)) fr, cast(nr_parcelas AS BIGINT) np FROM erp_ov_cabe),
si AS (SELECT nr_ov, sum(t) st, sum(d) sd, count(*) ni FROM it GROUP BY 1),
sp AS (SELECT nr_ov, sum(cast(vl_pgto AS DECIMAL(14,2))) sv, count(*) npg, count_if(cd_status_pgto='APROVADO') nap, count_if(cd_status_pgto='ESTORNADO') nes FROM erp_fn_pgto GROUP BY 1)
SELECT 'item: vl_tot_item <> qt*vl_unit-desc' AS chk, count(*) AS n FROM it WHERE abs(t-(q*u-d))>0.01
UNION ALL SELECT 'item: qt_item=0 ou vl_unit=0', count(*) FROM it WHERE q=0 OR u=0
UNION ALL SELECT 'item: vl_unit <> vl_preco do produto', count(*) FROM it JOIN erp_it_prod p ON it.cod_prod=p.cod_prod WHERE abs(u-cast(p.vl_preco AS DECIMAL(14,2)))>0.01
UNION ALL SELECT 'item: vl_unit < vl_custo do produto', count(*) FROM it JOIN erp_it_prod p ON it.cod_prod=p.cod_prod WHERE u<cast(p.vl_custo AS DECIMAL(14,2))
UNION ALL SELECT 'prod: vl_preco < vl_custo', count(*) FROM erp_it_prod WHERE cast(vl_preco AS DECIMAL(14,2))<cast(vl_custo AS DECIMAL(14,2))
UNION ALL SELECT 'cabe: vl_tot <> soma itens', count(*) FROM cb JOIN si ON cb.nr_ov=si.nr_ov WHERE abs(cb.tot-si.st)>0.01
UNION ALL SELECT 'cabe: vl_tot <> soma itens - desc + frete', count(*) FROM cb JOIN si ON cb.nr_ov=si.nr_ov WHERE abs(cb.tot-(si.st-cb.dsc+cb.fr))>0.01
UNION ALL SELECT 'cabe: vl_desc > vl_tot', count(*) FROM cb WHERE dsc>tot
UNION ALL SELECT 'cabe: soma pgto <> vl_tot (tol 0,05)', count(*) FROM cb JOIN sp ON cb.nr_ov=sp.nr_ov WHERE abs(cb.tot-sp.sv)>0.05
UNION ALL SELECT 'cabe: qtd pgtos <> nr_parcelas', count(*) FROM cb JOIN sp ON cb.nr_ov=sp.nr_ov WHERE cb.np<>sp.npg
UNION ALL SELECT 'cabe: PAGO sem pgto aprovado', count(*) FROM cb LEFT JOIN sp ON cb.nr_ov=sp.nr_ov WHERE cb.cd_status='PAGO' AND coalesce(sp.nap,0)=0
UNION ALL SELECT 'cabe: PAGO sem nenhum pgto', count(*) FROM cb LEFT JOIN sp ON cb.nr_ov=sp.nr_ov WHERE cb.cd_status='PAGO' AND sp.nr_ov IS NULL
UNION ALL SELECT 'cabe: CANCELADO com pgto aprovado', count(*) FROM cb JOIN sp ON cb.nr_ov=sp.nr_ov WHERE cb.cd_status='CANCELADO' AND sp.nap>0
UNION ALL SELECT 'cabe: PENDENTE com pgto aprovado', count(*) FROM cb JOIN sp ON cb.nr_ov=sp.nr_ov WHERE cb.cd_status='PENDENTE' AND sp.nap>0
UNION ALL SELECT 'cabe: DEVOLVIDO sem estorno', count(*) FROM cb LEFT JOIN sp ON cb.nr_ov=sp.nr_ov WHERE cb.cd_status='DEVOLVIDO' AND coalesce(sp.nes,0)=0
UNION ALL SELECT 'cabe: pgto (forma) <> pgto do pedido (normalizado)', count(DISTINCT g.nr_ov) FROM erp_fn_pgto g JOIN cb ON cb.nr_ov=g.nr_ov WHERE upper(replace(g.cd_pgto,' ','_'))<>upper(replace(cb.cd_pgto,' ','_'))
UNION ALL SELECT 'cabe: pedidos com vl_tot maior que 10000', count(*) FROM cb WHERE tot>10000
UNION ALL SELECT 'prod: cd_categ com mais de 1 ds_categ normalizada', count(*) FROM (SELECT cd_categ FROM erp_it_prod GROUP BY 1 HAVING count(DISTINCT lower(normalize(ds_categ, nfd))) > 1)
