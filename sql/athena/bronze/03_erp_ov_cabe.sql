-- Tabela externa da camada Bronze: le o CSV gravado pela Lambda de extracao.
-- Todas as colunas sao string (dado bruto, sem tipagem). Cada execucao da Lambda grava um arquivo
-- novo na pasta, e a tabela le todos eles: reextrair duplica as linhas ate a Silver deduplicar.
CREATE EXTERNAL TABLE IF NOT EXISTS bronze.erp_ov_cabe (
    nr_ov STRING,
    cod_clie STRING,
    dt_ov STRING,
    vl_tot STRING,
    vl_desc STRING,
    vl_frete STRING,
    cd_status STRING,
    cd_canal STRING,
    cd_pgto STRING,
    dt_pgto STRING,
    nr_parcelas STRING
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
STORED AS TEXTFILE
LOCATION 's3://amnz-s3-datalake-ecommerce/bronze/erp_ov_cabe/'
TBLPROPERTIES ('skip.header.line.count' = '1');
