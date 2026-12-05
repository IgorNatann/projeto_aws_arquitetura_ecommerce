-- AWS (RDS) - usuario de leitura do Extractor, autenticado por IAM (sem senha).
-- Idempotente: aplicado a cada invocacao da Lambda oltp-loader.
-- Nao roda no Docker: o papel rds_iam so existe no RDS.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'etl_reader') THEN
        CREATE ROLE etl_reader LOGIN;
    END IF;
END
$$;

GRANT rds_iam TO etl_reader;
GRANT CONNECT ON DATABASE ecommerce TO etl_reader;
GRANT USAGE ON SCHEMA rds_erp_ecommerce TO etl_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA rds_erp_ecommerce TO etl_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA rds_erp_ecommerce GRANT SELECT ON TABLES TO etl_reader;
