-- AWS (RDS) - usuario do engenheiro de dados, com acesso total ao schema do projeto.
-- Mesmo nome do usuario IAM (engenheiro-dados-igor): uma identidade so na AWS e no banco.
-- O hifen exige aspas duplas no PostgreSQL ("engenheiro-dados-igor").
-- Idempotente: aplicado por scripts/apply_oltp.py --aws, como root.
--
-- O schema e os objetos passam a pertencer ao papel de grupo
-- rds_erp_ecommerce_owner (sem login). O root e o engenheiro-dados-igor sao membros:
-- os dois podem criar, alterar, apagar e escrever em tudo do schema, sem dar ao
-- engenheiro poderes de administrador da instancia (rds_superuser).
-- A senha nao fica aqui: defina com scripts/rds_admin.py senha --usuario engenheiro-dados-igor.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rds_erp_ecommerce_owner') THEN
        CREATE ROLE rds_erp_ecommerce_owner NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'engenheiro-dados-igor') THEN
        CREATE ROLE "engenheiro-dados-igor" LOGIN;
    END IF;
END
$$;

GRANT rds_erp_ecommerce_owner TO "engenheiro-dados-igor";
-- O usuario que aplica o script (root) continua com poder total sobre os objetos.
GRANT rds_erp_ecommerce_owner TO current_user;

DO $$
DECLARE
    obj record;
BEGIN
    EXECUTE format(
        'GRANT CONNECT, CREATE, TEMPORARY ON DATABASE %I TO rds_erp_ecommerce_owner',
        current_database()
    );
    ALTER SCHEMA rds_erp_ecommerce OWNER TO rds_erp_ecommerce_owner;

    -- Tabelas, views e views materializadas (as sequencias do SERIAL acompanham a tabela).
    FOR obj IN
        SELECT c.relname, c.relkind
        FROM pg_class AS c
        INNER JOIN pg_namespace AS n ON c.relnamespace = n.oid
        WHERE n.nspname = 'rds_erp_ecommerce' AND c.relkind IN ('r', 'p', 'v', 'm')
    LOOP
        EXECUTE format(
            'ALTER %s rds_erp_ecommerce.%I OWNER TO rds_erp_ecommerce_owner',
            CASE obj.relkind
                WHEN 'v' THEN 'VIEW'
                WHEN 'm' THEN 'MATERIALIZED VIEW'
                ELSE 'TABLE'
            END,
            obj.relname
        );
    END LOOP;

    -- Funcoes (ex.: gerar_dados_pedidos).
    FOR obj IN
        SELECT p.oid::regprocedure AS signature
        FROM pg_proc AS p
        INNER JOIN pg_namespace AS n ON p.pronamespace = n.oid
        WHERE n.nspname = 'rds_erp_ecommerce'
    LOOP
        EXECUTE format('ALTER ROUTINE %s OWNER TO rds_erp_ecommerce_owner', obj.signature);
    END LOOP;
END
$$;

-- O etl_reader (01_etl_reader.sql, usado pela extracao) continua lendo as tabelas criadas
-- depois, por qualquer membro do grupo dono.
ALTER DEFAULT PRIVILEGES FOR ROLE rds_erp_ecommerce_owner IN SCHEMA rds_erp_ecommerce
GRANT SELECT ON TABLES TO etl_reader;
