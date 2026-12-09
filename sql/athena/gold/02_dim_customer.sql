-- Tabela dim_customer da Gold: Clientes (SCD tipo 1: estado atual), com o membro desconhecido -1.
-- Parquet gravado pela Lambda lambda_gold (pipeline.lambda_transform_gold), uma tabela por evento.
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/gold.json (teste tests/test_athena_gold_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS gold.dim_customer (
    customer_key INT,
    id_cliente INT,
    nome STRING,
    tipo_pessoa STRING,
    uf STRING,
    cidade STRING,
    data_cadastro DATE,
    ativo BOOLEAN,
    possui_email BOOLEAN,
    possui_documento BOOLEAN,
    documento_dv_invalido BOOLEAN
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/gold/dim_customer/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
