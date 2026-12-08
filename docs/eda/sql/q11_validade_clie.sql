SELECT 'email invalido (nao NULL)' AS chk, count(*) AS n FROM erp_hp_clie WHERE upper(ds_email)<>'NULL' AND NOT regexp_like(ds_email,'^[^@\s]+@[^@\s]+\.[a-z]{2,}$')
UNION ALL SELECT 'cpfcnpj formato invalido', count(*) FROM erp_hp_clie WHERE upper(nr_cpfcnpj)<>'NULL' AND NOT regexp_like(nr_cpfcnpj,'^(\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})$')
UNION ALL SELECT 'F com doc nao-CPF', count(*) FROM erp_hp_clie WHERE tp_pessoa='F' AND upper(nr_cpfcnpj)<>'NULL' AND length(regexp_replace(nr_cpfcnpj,'\D',''))<>11
UNION ALL SELECT 'J com doc nao-CNPJ', count(*) FROM erp_hp_clie WHERE tp_pessoa='J' AND upper(nr_cpfcnpj)<>'NULL' AND length(regexp_replace(nr_cpfcnpj,'\D',''))<>14
UNION ALL SELECT 'doc com digitos repetidos/sequencia obvia (ex 000.111.222-33)', count(*) FROM erp_hp_clie WHERE regexp_like(regexp_replace(nr_cpfcnpj,'\D',''),'^(\d)\1+$') OR regexp_replace(nr_cpfcnpj,'\D','') IN ('00011122233')
UNION ALL SELECT 'cd_uf fora das 27 UFs', count(*) FROM erp_hp_clie WHERE cd_uf NOT IN ('AC','AL','AP','AM','BA','CE','DF','ES','GO','MA','MT','MS','MG','PA','PB','PR','PE','PI','RJ','RN','RS','RO','RR','SC','SP','SE','TO')
UNION ALL SELECT 'nome com espacos nas pontas', count(*) FROM erp_hp_clie WHERE nm_clie<>trim(nm_clie)
UNION ALL SELECT 'nr_parcelas fora de 1..12 (pedido)', count(*) FROM erp_ov_cabe WHERE cast(nr_parcelas AS BIGINT) NOT BETWEEN 1 AND 12
UNION ALL SELECT 'parcelas>1 em PIX/BOLETO/DEBITO (pedido)', count(*) FROM erp_ov_cabe WHERE cast(nr_parcelas AS BIGINT)>1 AND upper(replace(cd_pgto,' ','_'))<>'CARTAO_CREDITO'
UNION ALL SELECT 'vl_frete negativo ou > 200', count(*) FROM erp_ov_cabe WHERE cast(vl_frete AS DECIMAL(14,2))<0 OR cast(vl_frete AS DECIMAL(14,2))>200
UNION ALL SELECT 'qt_estq=0 (produto)', count(*) FROM erp_it_prod WHERE cast(qt_estq AS BIGINT)=0
UNION ALL SELECT 'categ: cd_categ vs prefixo do cd_sku', count(*) FROM erp_it_prod WHERE cd_sku NOT LIKE 'SKU-' || substr(cd_categ,1,4) || '-%' AND cd_sku NOT LIKE 'SKU-' || cd_categ || '-%'
