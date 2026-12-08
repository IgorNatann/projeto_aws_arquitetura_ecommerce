-- Tabela externa da camada Bronze: le o CSV gravado pela Lambda de extracao.
-- Todas as colunas sao string (dado bruto, sem tipagem). Cada execucao da Lambda grava um arquivo
-- novo na pasta, e a tabela le todos eles: reextrair duplica as linhas ate a Silver deduplicar.
CREATE EXTERNAL TABLE IF NOT EXISTS bronze.erp_ov_item (
    id_item STRING,
    nr_ov STRING,
    cod_prod STRING,
    qt_item STRING,
    vl_unit STRING,
    vl_tot_item STRING,
    vl_desc_item STRING,
    nr_seq STRING
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
STORED AS TEXTFILE
LOCATION 's3://amnz-s3-datalake-ecommerce/bronze/erp_ov_item/'
TBLPROPERTIES ('skip.header.line.count' = '1');
