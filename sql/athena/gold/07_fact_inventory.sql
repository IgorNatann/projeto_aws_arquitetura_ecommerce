-- Tabela fact_inventory da Gold: Posicao de estoque: um produto ativo por data de snapshot (append), particionada por year/month do snapshot.
-- Parquet gravado pela Lambda lambda_gold (pipeline.lambda_transform_gold), uma tabela por evento.
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/gold.json (teste tests/test_athena_gold_ddl.py).
-- Particionada pela data do snapshot (year/month). Carga APPEND: um arquivo por dia de snapshot. Partition projection, sem MSCK REPAIR.
CREATE EXTERNAL TABLE IF NOT EXISTS gold.fact_inventory (
    inventory_key BIGINT,
    date_key INT,
    product_key INT,
    estoque INT,
    custo_unitario DECIMAL(12,2),
    preco_unitario DECIMAL(12,2),
    valor_estoque DECIMAL(12,2)
)
PARTITIONED BY (`year` INT, `month` INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/gold/fact_inventory/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY',
    'projection.enabled' = 'true',
    'projection.year.type' = 'integer',
    'projection.year.range' = '0,2035',
    'projection.month.type' = 'integer',
    'projection.month.range' = '0,12',
    'projection.month.digits' = '2',
    'storage.location.template' = 's3://amnz-s3-datalake-ecommerce/gold/fact_inventory/year=${year}/month=${month}/'
);
