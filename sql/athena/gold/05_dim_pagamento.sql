-- Tabela dim_pagamento da Gold: Formas de pagamento distintas dos pedidos, com o membro desconhecido -1.
-- Parquet gravado pela Lambda lambda_gold (pipeline.lambda_transform_gold), uma tabela por evento.
-- Colunas e tipos iguais aos do contrato src/pipeline/contracts/gold.json (teste tests/test_athena_gold_ddl.py).
CREATE EXTERNAL TABLE IF NOT EXISTS gold.dim_pagamento (
    pagamento_key INT,
    forma_pagamento STRING,
    nome_forma_pagamento STRING,
    parcelavel BOOLEAN
)
ROW FORMAT SERDE 'org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe'
STORED AS INPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat'
OUTPUTFORMAT 'org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat'
LOCATION 's3://amnz-s3-datalake-ecommerce/gold/dim_pagamento/'
TBLPROPERTIES (
    'parquet.compression' = 'SNAPPY'
);
