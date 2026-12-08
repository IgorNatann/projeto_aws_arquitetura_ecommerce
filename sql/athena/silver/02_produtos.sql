-- Tabela produtos da Silver: Parquet gravado pela Lambda lambda_silver (pipeline.lambda_extract_silver.silver).
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/silver.json (teste tests/test_athena_silver_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS silver.produtos (
    id_produto INT,
    descricao STRING,
    codigo_categoria STRING,
    categoria STRING,
    preco DECIMAL(12,2),
    custo DECIMAL(12,2),
    estoque INT,
    sku STRING,
    data_cadastro DATE,
    ativo BOOLEAN,
    `_source_file` STRING,
    `_bronze_ts` TIMESTAMP,
    `_processed_at` TIMESTAMP
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/silver/produtos/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
