-- Tabela externa da camada Bronze: le o CSV gravado pela Lambda de extracao.
-- Todas as colunas sao string (dado bruto, sem tipagem). Cada execucao da Lambda grava um arquivo
-- novo na pasta, e a tabela le todos eles: reextrair duplica as linhas ate a Silver deduplicar.
CREATE EXTERNAL TABLE IF NOT EXISTS bronze.erp_fn_pgto (
    id_pgto STRING,
    nr_ov STRING,
    cd_pgto STRING,
    vl_pgto STRING,
    dt_pgto STRING,
    cd_status_pgto STRING,
    cd_nsu STRING,
    nr_parcela STRING
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
STORED AS TEXTFILE
LOCATION 's3://amnz-s3-datalake-ecommerce/bronze/erp_fn_pgto/'
TBLPROPERTIES ('skip.header.line.count' = '1');
