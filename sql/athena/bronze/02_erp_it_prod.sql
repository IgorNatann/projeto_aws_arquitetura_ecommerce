-- Tabela externa da camada Bronze: le o CSV gravado pela Lambda de extracao.
-- Todas as colunas sao string (dado bruto, sem tipagem). Cada execucao da Lambda grava um arquivo
-- novo na pasta, e a tabela le todos eles: reextrair duplica as linhas ate a Silver deduplicar.
CREATE EXTERNAL TABLE IF NOT EXISTS bronze.erp_it_prod (
    cod_prod STRING,
    ds_prod STRING,
    cd_categ STRING,
    ds_categ STRING,
    vl_preco STRING,
    vl_custo STRING,
    qt_estq STRING,
    cd_sku STRING,
    dt_cad STRING,
    st_ativo STRING
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
STORED AS TEXTFILE
LOCATION 's3://amnz-s3-datalake-ecommerce/bronze/erp_it_prod/'
TBLPROPERTIES ('skip.header.line.count' = '1');
