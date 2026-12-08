-- Tabela itens_pedido da Silver: Parquet gravado pela Lambda lambda_silver (pipeline.lambda_extract_silver.silver).
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/silver.json (teste tests/test_athena_silver_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS silver.itens_pedido (
    id_item INT,
    id_pedido INT,
    id_produto INT,
    quantidade INT,
    valor_unitario DECIMAL(12,2),
    valor_total DECIMAL(12,2),
    valor_desconto DECIMAL(12,2),
    sequencia INT,
    pedido_inexistente BOOLEAN,
    produto_inexistente BOOLEAN,
    `_source_file` STRING,
    `_bronze_ts` TIMESTAMP,
    `_processed_at` TIMESTAMP
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/silver/itens_pedido/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
