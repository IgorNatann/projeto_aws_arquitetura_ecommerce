-- AWS (RDS) - usuario de leitura da extracao, autenticado por IAM (sem senha).
-- Nao usado hoje: a autenticacao IAM esta desligada no RDS e a Lambda entra com o
-- usuario do segredo (docs/acesso-a-conta.md). Volta com a melhoria 2 (IAM auth).
-- Idempotente: aplicado por scripts/apply_oltp.py --aws (rodar de novo nao muda nada).
-- Nao roda no Docker: o papel rds_iam so existe no RDS.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'etl_reader') THEN
        CREATE ROLE etl_reader LOGIN;
    END IF;
END
$$;

GRANT rds_iam TO etl_reader;
-- Banco atual (o do PGDATABASE), sem fixar o nome.
DO $$
BEGIN
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO etl_reader', current_database());
END
$$;
GRANT USAGE ON SCHEMA rds_erp_ecommerce TO etl_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA rds_erp_ecommerce TO etl_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA rds_erp_ecommerce GRANT SELECT ON TABLES TO etl_reader;
