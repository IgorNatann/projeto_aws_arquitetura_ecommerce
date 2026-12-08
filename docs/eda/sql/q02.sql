SELECT 'erp_hp_clie' AS tbl, 'cod_clie' AS col, count(*) AS n, count_if(cod_clie IS NULL) AS nulos, count_if(trim(cod_clie) = '') AS vazios, count_if(upper(trim(cod_clie)) = 'NULL') AS txt_null, count(DISTINCT cod_clie) AS distintos, min(cod_clie) AS mn, max(cod_clie) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'nm_clie' AS col, count(*) AS n, count_if(nm_clie IS NULL) AS nulos, count_if(trim(nm_clie) = '') AS vazios, count_if(upper(trim(nm_clie)) = 'NULL') AS txt_null, count(DISTINCT nm_clie) AS distintos, min(nm_clie) AS mn, max(nm_clie) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'ds_email' AS col, count(*) AS n, count_if(ds_email IS NULL) AS nulos, count_if(trim(ds_email) = '') AS vazios, count_if(upper(trim(ds_email)) = 'NULL') AS txt_null, count(DISTINCT ds_email) AS distintos, min(ds_email) AS mn, max(ds_email) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'nr_cpfcnpj' AS col, count(*) AS n, count_if(nr_cpfcnpj IS NULL) AS nulos, count_if(trim(nr_cpfcnpj) = '') AS vazios, count_if(upper(trim(nr_cpfcnpj)) = 'NULL') AS txt_null, count(DISTINCT nr_cpfcnpj) AS distintos, min(nr_cpfcnpj) AS mn, max(nr_cpfcnpj) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'tp_pessoa' AS col, count(*) AS n, count_if(tp_pessoa IS NULL) AS nulos, count_if(trim(tp_pessoa) = '') AS vazios, count_if(upper(trim(tp_pessoa)) = 'NULL') AS txt_null, count(DISTINCT tp_pessoa) AS distintos, min(tp_pessoa) AS mn, max(tp_pessoa) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'dt_cad' AS col, count(*) AS n, count_if(dt_cad IS NULL) AS nulos, count_if(trim(dt_cad) = '') AS vazios, count_if(upper(trim(dt_cad)) = 'NULL') AS txt_null, count(DISTINCT dt_cad) AS distintos, min(dt_cad) AS mn, max(dt_cad) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'cd_uf' AS col, count(*) AS n, count_if(cd_uf IS NULL) AS nulos, count_if(trim(cd_uf) = '') AS vazios, count_if(upper(trim(cd_uf)) = 'NULL') AS txt_null, count(DISTINCT cd_uf) AS distintos, min(cd_uf) AS mn, max(cd_uf) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'nm_cidade' AS col, count(*) AS n, count_if(nm_cidade IS NULL) AS nulos, count_if(trim(nm_cidade) = '') AS vazios, count_if(upper(trim(nm_cidade)) = 'NULL') AS txt_null, count(DISTINCT nm_cidade) AS distintos, min(nm_cidade) AS mn, max(nm_cidade) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_hp_clie' AS tbl, 'st_ativo' AS col, count(*) AS n, count_if(st_ativo IS NULL) AS nulos, count_if(trim(st_ativo) = '') AS vazios, count_if(upper(trim(st_ativo)) = 'NULL') AS txt_null, count(DISTINCT st_ativo) AS distintos, min(st_ativo) AS mn, max(st_ativo) AS mx FROM erp_hp_clie
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'cod_prod' AS col, count(*) AS n, count_if(cod_prod IS NULL) AS nulos, count_if(trim(cod_prod) = '') AS vazios, count_if(upper(trim(cod_prod)) = 'NULL') AS txt_null, count(DISTINCT cod_prod) AS distintos, min(cod_prod) AS mn, max(cod_prod) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'ds_prod' AS col, count(*) AS n, count_if(ds_prod IS NULL) AS nulos, count_if(trim(ds_prod) = '') AS vazios, count_if(upper(trim(ds_prod)) = 'NULL') AS txt_null, count(DISTINCT ds_prod) AS distintos, min(ds_prod) AS mn, max(ds_prod) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'cd_categ' AS col, count(*) AS n, count_if(cd_categ IS NULL) AS nulos, count_if(trim(cd_categ) = '') AS vazios, count_if(upper(trim(cd_categ)) = 'NULL') AS txt_null, count(DISTINCT cd_categ) AS distintos, min(cd_categ) AS mn, max(cd_categ) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'ds_categ' AS col, count(*) AS n, count_if(ds_categ IS NULL) AS nulos, count_if(trim(ds_categ) = '') AS vazios, count_if(upper(trim(ds_categ)) = 'NULL') AS txt_null, count(DISTINCT ds_categ) AS distintos, min(ds_categ) AS mn, max(ds_categ) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'vl_preco' AS col, count(*) AS n, count_if(vl_preco IS NULL) AS nulos, count_if(trim(vl_preco) = '') AS vazios, count_if(upper(trim(vl_preco)) = 'NULL') AS txt_null, count(DISTINCT vl_preco) AS distintos, min(vl_preco) AS mn, max(vl_preco) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'vl_custo' AS col, count(*) AS n, count_if(vl_custo IS NULL) AS nulos, count_if(trim(vl_custo) = '') AS vazios, count_if(upper(trim(vl_custo)) = 'NULL') AS txt_null, count(DISTINCT vl_custo) AS distintos, min(vl_custo) AS mn, max(vl_custo) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'qt_estq' AS col, count(*) AS n, count_if(qt_estq IS NULL) AS nulos, count_if(trim(qt_estq) = '') AS vazios, count_if(upper(trim(qt_estq)) = 'NULL') AS txt_null, count(DISTINCT qt_estq) AS distintos, min(qt_estq) AS mn, max(qt_estq) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'cd_sku' AS col, count(*) AS n, count_if(cd_sku IS NULL) AS nulos, count_if(trim(cd_sku) = '') AS vazios, count_if(upper(trim(cd_sku)) = 'NULL') AS txt_null, count(DISTINCT cd_sku) AS distintos, min(cd_sku) AS mn, max(cd_sku) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'dt_cad' AS col, count(*) AS n, count_if(dt_cad IS NULL) AS nulos, count_if(trim(dt_cad) = '') AS vazios, count_if(upper(trim(dt_cad)) = 'NULL') AS txt_null, count(DISTINCT dt_cad) AS distintos, min(dt_cad) AS mn, max(dt_cad) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_it_prod' AS tbl, 'st_ativo' AS col, count(*) AS n, count_if(st_ativo IS NULL) AS nulos, count_if(trim(st_ativo) = '') AS vazios, count_if(upper(trim(st_ativo)) = 'NULL') AS txt_null, count(DISTINCT st_ativo) AS distintos, min(st_ativo) AS mn, max(st_ativo) AS mx FROM erp_it_prod
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'nr_ov' AS col, count(*) AS n, count_if(nr_ov IS NULL) AS nulos, count_if(trim(nr_ov) = '') AS vazios, count_if(upper(trim(nr_ov)) = 'NULL') AS txt_null, count(DISTINCT nr_ov) AS distintos, min(nr_ov) AS mn, max(nr_ov) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'cod_clie' AS col, count(*) AS n, count_if(cod_clie IS NULL) AS nulos, count_if(trim(cod_clie) = '') AS vazios, count_if(upper(trim(cod_clie)) = 'NULL') AS txt_null, count(DISTINCT cod_clie) AS distintos, min(cod_clie) AS mn, max(cod_clie) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'dt_ov' AS col, count(*) AS n, count_if(dt_ov IS NULL) AS nulos, count_if(trim(dt_ov) = '') AS vazios, count_if(upper(trim(dt_ov)) = 'NULL') AS txt_null, count(DISTINCT dt_ov) AS distintos, min(dt_ov) AS mn, max(dt_ov) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'vl_tot' AS col, count(*) AS n, count_if(vl_tot IS NULL) AS nulos, count_if(trim(vl_tot) = '') AS vazios, count_if(upper(trim(vl_tot)) = 'NULL') AS txt_null, count(DISTINCT vl_tot) AS distintos, min(vl_tot) AS mn, max(vl_tot) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'vl_desc' AS col, count(*) AS n, count_if(vl_desc IS NULL) AS nulos, count_if(trim(vl_desc) = '') AS vazios, count_if(upper(trim(vl_desc)) = 'NULL') AS txt_null, count(DISTINCT vl_desc) AS distintos, min(vl_desc) AS mn, max(vl_desc) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'vl_frete' AS col, count(*) AS n, count_if(vl_frete IS NULL) AS nulos, count_if(trim(vl_frete) = '') AS vazios, count_if(upper(trim(vl_frete)) = 'NULL') AS txt_null, count(DISTINCT vl_frete) AS distintos, min(vl_frete) AS mn, max(vl_frete) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'cd_status' AS col, count(*) AS n, count_if(cd_status IS NULL) AS nulos, count_if(trim(cd_status) = '') AS vazios, count_if(upper(trim(cd_status)) = 'NULL') AS txt_null, count(DISTINCT cd_status) AS distintos, min(cd_status) AS mn, max(cd_status) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'cd_canal' AS col, count(*) AS n, count_if(cd_canal IS NULL) AS nulos, count_if(trim(cd_canal) = '') AS vazios, count_if(upper(trim(cd_canal)) = 'NULL') AS txt_null, count(DISTINCT cd_canal) AS distintos, min(cd_canal) AS mn, max(cd_canal) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'cd_pgto' AS col, count(*) AS n, count_if(cd_pgto IS NULL) AS nulos, count_if(trim(cd_pgto) = '') AS vazios, count_if(upper(trim(cd_pgto)) = 'NULL') AS txt_null, count(DISTINCT cd_pgto) AS distintos, min(cd_pgto) AS mn, max(cd_pgto) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'dt_pgto' AS col, count(*) AS n, count_if(dt_pgto IS NULL) AS nulos, count_if(trim(dt_pgto) = '') AS vazios, count_if(upper(trim(dt_pgto)) = 'NULL') AS txt_null, count(DISTINCT dt_pgto) AS distintos, min(dt_pgto) AS mn, max(dt_pgto) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_cabe' AS tbl, 'nr_parcelas' AS col, count(*) AS n, count_if(nr_parcelas IS NULL) AS nulos, count_if(trim(nr_parcelas) = '') AS vazios, count_if(upper(trim(nr_parcelas)) = 'NULL') AS txt_null, count(DISTINCT nr_parcelas) AS distintos, min(nr_parcelas) AS mn, max(nr_parcelas) AS mx FROM erp_ov_cabe
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'id_item' AS col, count(*) AS n, count_if(id_item IS NULL) AS nulos, count_if(trim(id_item) = '') AS vazios, count_if(upper(trim(id_item)) = 'NULL') AS txt_null, count(DISTINCT id_item) AS distintos, min(id_item) AS mn, max(id_item) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'nr_ov' AS col, count(*) AS n, count_if(nr_ov IS NULL) AS nulos, count_if(trim(nr_ov) = '') AS vazios, count_if(upper(trim(nr_ov)) = 'NULL') AS txt_null, count(DISTINCT nr_ov) AS distintos, min(nr_ov) AS mn, max(nr_ov) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'cod_prod' AS col, count(*) AS n, count_if(cod_prod IS NULL) AS nulos, count_if(trim(cod_prod) = '') AS vazios, count_if(upper(trim(cod_prod)) = 'NULL') AS txt_null, count(DISTINCT cod_prod) AS distintos, min(cod_prod) AS mn, max(cod_prod) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'qt_item' AS col, count(*) AS n, count_if(qt_item IS NULL) AS nulos, count_if(trim(qt_item) = '') AS vazios, count_if(upper(trim(qt_item)) = 'NULL') AS txt_null, count(DISTINCT qt_item) AS distintos, min(qt_item) AS mn, max(qt_item) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'vl_unit' AS col, count(*) AS n, count_if(vl_unit IS NULL) AS nulos, count_if(trim(vl_unit) = '') AS vazios, count_if(upper(trim(vl_unit)) = 'NULL') AS txt_null, count(DISTINCT vl_unit) AS distintos, min(vl_unit) AS mn, max(vl_unit) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'vl_tot_item' AS col, count(*) AS n, count_if(vl_tot_item IS NULL) AS nulos, count_if(trim(vl_tot_item) = '') AS vazios, count_if(upper(trim(vl_tot_item)) = 'NULL') AS txt_null, count(DISTINCT vl_tot_item) AS distintos, min(vl_tot_item) AS mn, max(vl_tot_item) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'vl_desc_item' AS col, count(*) AS n, count_if(vl_desc_item IS NULL) AS nulos, count_if(trim(vl_desc_item) = '') AS vazios, count_if(upper(trim(vl_desc_item)) = 'NULL') AS txt_null, count(DISTINCT vl_desc_item) AS distintos, min(vl_desc_item) AS mn, max(vl_desc_item) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_ov_item' AS tbl, 'nr_seq' AS col, count(*) AS n, count_if(nr_seq IS NULL) AS nulos, count_if(trim(nr_seq) = '') AS vazios, count_if(upper(trim(nr_seq)) = 'NULL') AS txt_null, count(DISTINCT nr_seq) AS distintos, min(nr_seq) AS mn, max(nr_seq) AS mx FROM erp_ov_item
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'id_pgto' AS col, count(*) AS n, count_if(id_pgto IS NULL) AS nulos, count_if(trim(id_pgto) = '') AS vazios, count_if(upper(trim(id_pgto)) = 'NULL') AS txt_null, count(DISTINCT id_pgto) AS distintos, min(id_pgto) AS mn, max(id_pgto) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'nr_ov' AS col, count(*) AS n, count_if(nr_ov IS NULL) AS nulos, count_if(trim(nr_ov) = '') AS vazios, count_if(upper(trim(nr_ov)) = 'NULL') AS txt_null, count(DISTINCT nr_ov) AS distintos, min(nr_ov) AS mn, max(nr_ov) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'cd_pgto' AS col, count(*) AS n, count_if(cd_pgto IS NULL) AS nulos, count_if(trim(cd_pgto) = '') AS vazios, count_if(upper(trim(cd_pgto)) = 'NULL') AS txt_null, count(DISTINCT cd_pgto) AS distintos, min(cd_pgto) AS mn, max(cd_pgto) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'vl_pgto' AS col, count(*) AS n, count_if(vl_pgto IS NULL) AS nulos, count_if(trim(vl_pgto) = '') AS vazios, count_if(upper(trim(vl_pgto)) = 'NULL') AS txt_null, count(DISTINCT vl_pgto) AS distintos, min(vl_pgto) AS mn, max(vl_pgto) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'dt_pgto' AS col, count(*) AS n, count_if(dt_pgto IS NULL) AS nulos, count_if(trim(dt_pgto) = '') AS vazios, count_if(upper(trim(dt_pgto)) = 'NULL') AS txt_null, count(DISTINCT dt_pgto) AS distintos, min(dt_pgto) AS mn, max(dt_pgto) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'cd_status_pgto' AS col, count(*) AS n, count_if(cd_status_pgto IS NULL) AS nulos, count_if(trim(cd_status_pgto) = '') AS vazios, count_if(upper(trim(cd_status_pgto)) = 'NULL') AS txt_null, count(DISTINCT cd_status_pgto) AS distintos, min(cd_status_pgto) AS mn, max(cd_status_pgto) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'cd_nsu' AS col, count(*) AS n, count_if(cd_nsu IS NULL) AS nulos, count_if(trim(cd_nsu) = '') AS vazios, count_if(upper(trim(cd_nsu)) = 'NULL') AS txt_null, count(DISTINCT cd_nsu) AS distintos, min(cd_nsu) AS mn, max(cd_nsu) AS mx FROM erp_fn_pgto
UNION ALL
SELECT 'erp_fn_pgto' AS tbl, 'nr_parcela' AS col, count(*) AS n, count_if(nr_parcela IS NULL) AS nulos, count_if(trim(nr_parcela) = '') AS vazios, count_if(upper(trim(nr_parcela)) = 'NULL') AS txt_null, count(DISTINCT nr_parcela) AS distintos, min(nr_parcela) AS mn, max(nr_parcela) AS mx FROM erp_fn_pgto
