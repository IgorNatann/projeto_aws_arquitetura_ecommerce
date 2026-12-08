-- Tabela clientes da Silver: Parquet gravado pela Lambda lambda_silver (pipeline.lambda_extract_silver.silver).
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/silver.json (teste tests/test_athena_silver_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS silver.clientes (
    id_cliente INT,
    nome STRING,
    email STRING,
    documento STRING,
    tipo_pessoa STRING,
    data_cadastro DATE,
    uf STRING,
    cidade STRING,
    ativo BOOLEAN,
    documento_dv_invalido BOOLEAN,
    `_source_file` STRING,
    `_bronze_ts` TIMESTAMP,
    `_processed_at` TIMESTAMP
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/silver/clientes/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
