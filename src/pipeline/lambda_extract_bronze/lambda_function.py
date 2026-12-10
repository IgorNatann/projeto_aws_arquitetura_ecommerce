"""Lambda de extracao: RDS PostgreSQL -> S3 Bronze (um CSV por tabela, extracao completa).

Autenticacao no banco por IAM (ADR 0014): a Lambda gera um token temporario do RDS
(``generate_db_auth_token``, uma assinatura SigV4 feita localmente com a role da funcao,
sem chamada de rede) e entra com o usuario ``etl_reader`` (papel ``rds_iam``, so leitura).
Nao ha senha nem Secrets Manager, entao a Lambda na VPC nao precisa do Interface Endpoint.

O token vale 15 minutos e so e aceito por TLS: a conexao usa ``sslmode=verify-full`` com o
pacote de CAs do RDS (``global-bundle.pem``, ao lado deste arquivo, baixado de
https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem).
"""

from __future__ import annotations

import csv
import io
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

CA_BUNDLE = Path(__file__).resolve().parent / "global-bundle.pem"
SOURCE_SCHEMA = "rds_erp_ecommerce"
TABLES = ["erp_hp_clie", "erp_it_prod", "erp_ov_cabe", "erp_ov_item", "erp_fn_pgto"]


@dataclass(frozen=True)
class Settings:
    host: str
    port: int
    dbname: str
    user: str
    bucket: str
    region: str | None


def settings_from_env(env: Mapping[str, str] | None = None) -> Settings:
    """Le a configuracao das variaveis de ambiente definidas no template.yaml."""
    env = os.environ if env is None else env
    missing = [name for name in ("DB_HOST", "S3_BUCKET") if not env.get(name)]
    if missing:
        raise ValueError(f"Variaveis ausentes: {', '.join(missing)}")
    return Settings(
        host=env["DB_HOST"],
        port=int(env.get("DB_PORT") or 5432),
        dbname=env.get("DB_NAME") or "postgres",
        user=env.get("DB_USER") or "etl_reader",
        bucket=env["S3_BUCKET"],
        region=env.get("AWS_REGION"),
    )


def auth_token(cfg: Settings, rds_client: Any = None) -> str:
    """Token IAM do RDS (15 minutos). E uma URL pre-assinada, gerada sem chamada de rede."""
    client = rds_client or boto3.client("rds", region_name=cfg.region)
    return client.generate_db_auth_token(
        DBHostname=cfg.host, Port=cfg.port, DBUsername=cfg.user, Region=cfg.region
    )


def connection_params(cfg: Settings, token: str) -> dict[str, Any]:
    """Parametros do psycopg2: o token entra como senha, sempre por TLS com verificacao."""
    return {
        "host": cfg.host,
        "port": cfg.port,
        "dbname": cfg.dbname,
        "user": cfg.user,
        "password": token,
        "sslmode": "verify-full",
        "sslrootcert": str(CA_BUNDLE),
        "connect_timeout": 10,
        "application_name": "lambda_extract_bronze",
    }


def get_connection(cfg: Settings, rds_client: Any = None):
    """Abre a conexao com o RDS usando um token novo (um por invocacao)."""
    import psycopg2

    return psycopg2.connect(**connection_params(cfg, auth_token(cfg, rds_client)))


def extract_table(cursor, table_name: str) -> tuple[list[str], list[tuple]]:
    """Executa SELECT * na tabela e retorna os dados com headers."""
    from psycopg2 import sql

    cursor.execute(
        sql.SQL("SELECT * FROM {}.{}").format(
            sql.Identifier(SOURCE_SCHEMA), sql.Identifier(table_name)
        )
    )
    columns = [desc[0] for desc in cursor.description]
    rows = cursor.fetchall()
    return columns, rows


def write_csv_to_s3(s3_client, bucket: str, columns, rows, table_name: str, timestamp: str) -> str:
    """Escreve os dados em CSV no S3 na camada Bronze."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(columns)
    writer.writerows(rows)
    s3_key = f"bronze/{table_name}/{table_name}_{timestamp}.csv"
    s3_client.put_object(Bucket=bucket, Key=s3_key, Body=output.getvalue(), ContentType="text/csv")
    return s3_key


def handler(event, context, *, connect=get_connection, s3_client=None, extract=extract_table):
    """Handler principal da Lambda. Os argumentos nomeados existem para os testes."""
    cfg = settings_from_env()
    s3_client = s3_client or boto3.client("s3")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    logger.info(f"Iniciando extração Bronze - {timestamp} (usuario {cfg.user}, auth IAM)")

    conn = None
    results = {}
    try:
        conn = connect(cfg)
        cursor = conn.cursor()
        for table_name in TABLES:
            logger.info(f"Extraindo tabela: {table_name}")
            columns, rows = extract(cursor, table_name)
            s3_key = write_csv_to_s3(s3_client, cfg.bucket, columns, rows, table_name, timestamp)
            results[table_name] = {"rows_extracted": len(rows), "s3_key": s3_key}
            logger.info(f"{len(rows)} registros salvos em s3://{cfg.bucket}/{s3_key}")
        cursor.close()
        return {
            "statusCode": 200,
            "body": {
                "message": "Extração Bronze concluída com sucesso",
                "timestamp": timestamp,
                "tables": results,
                "s3_bucket": cfg.bucket,
            },
        }
    except Exception as e:
        logger.error(f"Erro na extração: {e}")
        raise
    finally:
        if conn:
            conn.close()
