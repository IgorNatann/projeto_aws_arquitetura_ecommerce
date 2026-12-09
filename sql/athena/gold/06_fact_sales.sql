-- Tabela fact_sales da Gold: Vendas: uma linha por item de pedido PAGO, particionada por year/month da data de pagamento.
-- Parquet gravado pela Lambda lambda_gold (pipeline.lambda_transform_gold), uma tabela por evento.
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/gold.json (teste tests/test_athena_gold_ddl.py).
-- Particionada pela data do pagamento (year/month); sem data = year=0/month=00. Partition projection, sem MSCK REPAIR.
CREATE EXTERNAL TABLE IF NOT EXISTS gold.fact_sales (
    sale_key BIGINT,
    date_key INT,
    product_key INT,
    customer_key INT,
    canal_key INT,
    pagamento_key INT,
    id_pedido INT,
    sequencia INT,
    quantidade INT,
    valor_unitario DECIMAL(12,2),
    valor_total DECIMAL(12,2),
    valor_desconto DECIMAL(12,2),
    desconto_rateado DECIMAL(12,2),
    frete_rateado DECIMAL(12,2),
    receita_liquida DECIMAL(12,2),
    parcelas INT,
    calculo_inconsistente BOOLEAN,
    sem_pagamento BOOLEAN,
    data_ambigua BOOLEAN
)
PARTITIONED BY (`year` INT, `month` INT)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/gold/fact_sales/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY',
    'projection.enabled' = 'true',
    'projection.year.type' = 'integer',
    'projection.year.range' = '0,2035',
    'projection.month.type' = 'integer',
    'projection.month.range' = '0,12',
    'projection.month.digits' = '2',
    'storage.location.template' = 's3://amnz-s3-datalake-ecommerce/gold/fact_sales/year=${year}/month=${month}/'
);
