-- Tabela pagamentos da Silver: Parquet gravado pela Lambda lambda_silver (pipeline.lambda_extract_silver.silver).
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/silver.json (teste tests/test_athena_silver_ddl.py).
-- Particionada por data_pagamento (year/month); sem data = year=0/month=00. Partition projection, sem MSCK REPAIR.
CREATE EXTERNAL TABLE IF NOT EXISTS silver.pagamentos (
    id_pagamento INT,
    id_pedido INT,
    forma_pagamento STRING,
    valor DECIMAL(12,2),
    data_pagamento DATE,
    data_ambigua BOOLEAN,
    `status` STRING,
    nsu STRING,
    parcela INT,
    parcela_em_boleto BOOLEAN,
    `_source_file` STRING,
    `_bronze_ts` TIMESTAMP,
    `_processed_at` TIMESTAMP
)
PARTITIONED BY (`year` INT, `month` INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/silver/pagamentos/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY',
    'projection.enabled' = 'true',
    'projection.year.type' = 'integer',
    'projection.year.range' = '0,2035',
    'projection.month.type' = 'integer',
    'projection.month.range' = '0,12',
    'projection.month.digits' = '2',
    'storage.location.template' = 's3://amnz-s3-datalake-ecommerce/silver/pagamentos/year=${year}/month=${month}/'
);
