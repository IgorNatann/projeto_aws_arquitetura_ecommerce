"""Conexao com o PostgreSQL de origem (RDS na AWS ou Docker local).

Tres modos de autenticacao, escolhidos por DB_AUTH:

- ``iam``: token temporario do RDS (IAM database authentication). E o modo do
  Extractor: nenhuma senha existe, e gerar o token e uma assinatura local, sem
  chamada de rede (a Lambda na VPC nao precisa de NAT nem de endpoint).
- ``secret``: usuario e senha lidos do Secrets Manager (segredo gerenciado pelo
  RDS). Usado so pela Lambda de carga do OLTP, via Interface Endpoint.
- ``password``: senha em DB_PASSWORD. Apenas para o ambiente local (Docker).
"""

from __future__ import annotations

import json
import os
import ssl
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

RDS_CA_BUNDLE = Path(__file__).resolve().parent / "certs" / "rds-global-bundle.pem"
AUTH_MODES = ("iam", "secret", "password")
REQUIRED_BY_AUTH = {
    "iam": ("DB_USER",),
    "secret": ("DB_SECRET_ARN",),
    "password": ("DB_USER", "DB_PASSWORD"),
}


@dataclass(frozen=True)
class DbSettings:
    host: str
    port: int
    database: str
    auth: str
    user: str | None = None
    password: str | None = None
    secret_arn: str | None = None
    ssl: bool = True
    region: str | None = None


def settings_from_env(env: Mapping[str, str] | None = None) -> DbSettings:
    """Le a configuracao das variaveis DB_* (definidas pelo Terraform ou pelo teste)."""
    env = os.environ if env is None else env
    auth = env.get("DB_AUTH", "iam")
    if auth not in AUTH_MODES:
        raise ValueError(f"DB_AUTH invalido: {auth!r} (use {', '.join(AUTH_MODES)})")
    required = ("DB_HOST", "DB_NAME", *REQUIRED_BY_AUTH[auth])
    missing = [name for name in required if not env.get(name)]
    if missing:
        raise ValueError(f"Variaveis ausentes: {', '.join(missing)}")
    return DbSettings(
        host=env["DB_HOST"],
        port=int(env.get("DB_PORT") or 5432),
        database=env["DB_NAME"],
        auth=auth,
        user=env.get("DB_USER"),
        password=env.get("DB_PASSWORD"),
        secret_arn=env.get("DB_SECRET_ARN"),
        ssl=env.get("DB_SSL", "true").lower() == "true",
        region=env.get("AWS_REGION"),
    )


def resolve_credentials(settings: DbSettings, session: Any = None) -> tuple[str, str]:
    """Retorna (usuario, senha ou token) conforme o modo de autenticacao."""
    if settings.auth == "password":
        return settings.user, settings.password
    import boto3

    session = session or boto3.session.Session(region_name=settings.region)
    if settings.auth == "iam":
        token = session.client("rds").generate_db_auth_token(
            DBHostname=settings.host, Port=settings.port, DBUsername=settings.user
        )
        return settings.user, token
    secret = session.client("secretsmanager").get_secret_value(SecretId=settings.secret_arn)
    payload = json.loads(secret["SecretString"])
    return payload["username"], payload["password"]


def ssl_context(settings: DbSettings) -> ssl.SSLContext | None:
    """TLS com verificacao do certificado do RDS (CA empacotada junto do codigo)."""
    if not settings.ssl:
        return None
    if RDS_CA_BUNDLE.is_file():
        return ssl.create_default_context(cafile=str(RDS_CA_BUNDLE))
    return ssl.create_default_context()


def connect(settings: DbSettings, session: Any = None):
    """Abre uma conexao pg8000 (driver puro Python, incluso na layer do AWS SDK for pandas)."""
    import pg8000.native

    user, password = resolve_credentials(settings, session)
    return pg8000.native.Connection(
        user=user,
        password=password,
        host=settings.host,
        port=settings.port,
        database=settings.database,
        ssl_context=ssl_context(settings),
        timeout=60,
        application_name="ecom-dp-pipeline",
    )
