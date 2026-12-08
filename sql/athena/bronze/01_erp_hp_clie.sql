-- Tabela externa da camada Bronze: le o CSV gravado pela Lambda de extracao.
-- Todas as colunas sao string (dado bruto, sem tipagem). Cada execucao da Lambda grava um arquivo
-- novo na pasta, e a tabela le todos eles: reextrair duplica as linhas ate a Silver deduplicar.
CREATE EXTERNAL TABLE IF NOT EXISTS bronze.erp_hp_clie (
    cod_clie STRING,
    nm_clie STRING,
    ds_email STRING,
    nr_cpfcnpj STRING,
    tp_pessoa STRING,
    dt_cad STRING,
    cd_uf STRING,
    nm_cidade STRING,
    st_ativo STRING
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.serde2.OpenCSVSerde'
WITH SERDEPROPERTIES ('separatorChar' = ',', 'quoteChar' = '"')
STORED AS TEXTFILE
LOCATION 's3://amnz-s3-datalake-ecommerce/bronze/erp_hp_clie/'
TBLPROPERTIES ('skip.header.line.count' = '1');
