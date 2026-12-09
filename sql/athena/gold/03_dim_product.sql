-- Tabela dim_product da Gold: Produtos (SCD tipo 1: estado atual), sem estoque, com o membro desconhecido -1.
-- Parquet gravado pela Lambda lambda_gold (pipeline.lambda_transform_gold), uma tabela por evento.
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/gold.json (teste tests/test_athena_gold_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS gold.dim_product (
    product_key INT,
    id_produto INT,
    descricao STRING,
    codigo_categoria STRING,
    categoria STRING,
    sku STRING,
    preco_atual DECIMAL(12,2),
    custo_atual DECIMAL(12,2),
    data_cadastro DATE,
    ativo BOOLEAN
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/gold/dim_product/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
