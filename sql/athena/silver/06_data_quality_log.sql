-- Tabela data_quality_log da Silver: Parquet gravado pela Lambda lambda_silver (pipeline.lambda_extract_silver.silver).
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/silver.json (teste tests/test_athena_silver_ddl.py).
-- Particoes table_name, year e month da EXECUCAO, por partition projection (sem MSCK REPAIR).
CREATE EXTERNAL TABLE IF NOT EXISTS silver.data_quality_log (
    run_timestamp TIMESTAMP,
    source_s3_key STRING,
    row_original STRING,
    validation_step STRING,
    field_name STRING,
    field_value STRING,
    action_taken STRING
)
PARTITIONED BY (table_name STRING, year INT, month INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/silver/data_quality_log/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY',
    'projection.enabled' = 'true',
    'projection.table_name.type' = 'enum',
    'projection.table_name.values' = 'clientes,produtos,pagamentos,pedidos,itens_pedido',
    'projection.year.type' = 'integer',
    'projection.year.range' = '2026,2035',
    'projection.month.type' = 'integer',
    'projection.month.range' = '1,12',
    'projection.month.digits' = '2',
    'storage.location.template' = 's3://amnz-s3-datalake-ecommerce/silver/data_quality_log/table_name=${table_name}/year=${year}/month=${month}/'
);
