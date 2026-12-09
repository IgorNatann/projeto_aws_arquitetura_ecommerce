-- Tabela dim_date da Gold: Calendario, um dia por linha, gerado por codigo (2020 a 2030 por padrao), com feriados nacionais.
-- Parquet gravado pela Lambda lambda_gold (pipeline.lambda_transform_gold), uma tabela por evento.
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/gold.json (teste tests/test_athena_gold_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS gold.dim_date (
    date_key INT,
    full_date DATE,
    `year` INT,
    `quarter` INT,
    `month` INT,
    month_name STRING,
    `day` INT,
    day_name STRING,
    is_weekend BOOLEAN,
    week_of_year INT,
    is_holiday BOOLEAN,
    holiday_name STRING,
    is_business_day BOOLEAN
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/gold/dim_date/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
